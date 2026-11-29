"""Show Edward's Singapore Maths lessons as 1.5 hours each on the hourly price.

The course alternates 1.25h and 1.75h, and each lesson still counts as one
lesson. Only the displayed hourly price uses 1.5 hours. Hours, deductions,
stored fees, pay and dividend amounts are not changed.
"""
import os
import sqlite3
import sys
from datetime import datetime, timezone

import backup

KEY = 'edward_nominal_v1'
MINUTES = 90


def _log(lines):
    print('\n'.join(lines), file=sys.stderr, flush=True)


def _marked(c):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='app_meta'").fetchone():
        return False
    return c.execute('SELECT 1 FROM app_meta WHERE key=?', (KEY,)).fetchone() is not None


def _has(c, name):
    return c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def _year_six(row):
    blob = ' '.join(str(row[key] or '') for key in ('grade', 'level_code', 'study_level', 'course'))
    folded = blob.casefold().replace(' ', '')
    return row['level_code'] == 'Y6' or 'year6' in folded or 'y6' in folded or '6年级' in blob


def _matches(c):
    if not _has(c, 'students'):
        return []
    found = []
    for row in c.execute('''SELECT s.id, s.name, s.course, s.grade, s.level_code, s.study_level,
            s.nominal_minutes, s.balance, s.custom_hourly_cents,
            ct.name type_name, sb.name subject_name
            FROM students s
            LEFT JOIN course_types ct ON ct.id=s.course_type_id
            LEFT JOIN subjects sb ON sb.id=s.subject_id
            WHERE IFNULL(s.voided,0)=0 AND IFNULL(s.archived,0)=0'''):
        name = ' '.join(str(row['name'] or '').split()).casefold()
        subject = str(row['subject_name'] or row['course'] or '')
        kind = str(row['type_name'] or '')
        if name != 'edward' or '新加坡数学' not in subject or kind != '一对一':
            continue
        found.append(row)
    if len(found) <= 1:
        return found
    narrowed = [row for row in found if _year_six(row)]
    return narrowed or found


def _preview(c, row):
    import pricing
    student = dict(row)
    before = pricing.course_rate(c, student)
    student['nominal_minutes'] = MINUTES
    after = pricing.course_rate(c, student)
    return before, after


def _production(db_path):
    real = os.path.realpath(db_path) if db_path else ''
    return real == '/var/data/lessons.sqlite3' or real.startswith('/var/data/')


def _backup(db_path):
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')
    destination = f'/var/data/backup-edward-nominal-{stamp}.sqlite3'
    backup.write_snapshot(db_path, destination)
    return destination


def run(c, db_path):
    try:
        if _marked(c):
            return
        import pricing
        pricing.ensure_enrolment_price(c)
        matches = _matches(c)
    except sqlite3.Error as exc:
        _log([f'Edward 的课时长度没有读成：{exc}'])
        return
    if len(matches) != 1:
        if matches:
            _log([f'Edward 的新加坡数学一对一有 {len(matches)} 门（{"、".join("#%s" % row["id"] for row in matches)}），这次不改。'])
        elif _has(c, 'students') and c.execute('SELECT COUNT(*) n FROM students').fetchone()['n']:
            _log(['没有找到 Edward 的 Year 6 新加坡数学一对一，这次不改。'])
        return
    row = matches[0]
    try:
        before, after = _preview(c, row)
        preview = [
            f'DRY-RUN  Edward 课程 #{row["id"]} {row["subject_name"] or row["course"]} {row["type_name"] or ""}',
            f'年级 {row["grade"] or row["level_code"] or ""}。每次按 1.5 小时计。',
            f'单价 {before["hourly_label"]} → {after["hourly_label"]}。课时、扣课、课酬和分红金额不改。',
        ]
    except Exception as exc:
        preview = [f'DRY-RUN  Edward 课程 #{row["id"]} 每次按 1.5 小时计。单价暂时算不出：{exc}']
    _log(preview)
    if int(row['nominal_minutes'] or 0) == MINUTES:
        c.execute('INSERT OR IGNORE INTO app_meta(key, value) VALUES(?,?)', (KEY, '1'))
        _log(['已经是 1.5 小时，没有再改数据。'])
        return
    if _production(db_path):
        try:
            copied = _backup(db_path)
        except (OSError, FileExistsError, FileNotFoundError, RuntimeError) as exc:
            _log([f'备份没有写成，这次不改：{exc}'])
            return
        _log([f'已备份到 {copied}，没有替换正在用的数据库。'])
    c.execute('SAVEPOINT edward_nominal')
    try:
        c.execute('UPDATE students SET nominal_minutes=? WHERE id=?', (MINUTES, row['id']))
        c.execute('INSERT INTO app_meta(key, value) VALUES(?,?)', (KEY, '1'))
    except Exception as exc:
        c.execute('ROLLBACK TO edward_nominal')
        c.execute('RELEASE edward_nominal')
        _log([f'没有改成 1.5 小时：{exc}'])
        return
    c.execute('RELEASE edward_nominal')
    _log([f'APPLY  Edward 课程 #{row["id"]} 每次按 1.5 小时计。其他数据没改。'])
