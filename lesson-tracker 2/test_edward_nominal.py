"""Edward's displayed hourly price uses 1.5 hours. Nothing else on the course changes."""
import os
import tempfile
import unittest
import uuid
from pathlib import Path

os.environ['LESSON_DB'] = str(Path(tempfile.mkdtemp()) / 'edward.sqlite3')
os.environ['LESSON_DEMO'] = '0'
os.environ['LESSON_SECURE_COOKIE'] = '0'

import edward_nominal
import server


class EdwardNominalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.initialize()

    def course(self, name, subject, kind='一对一', balance=800, hourly=10000, archived=0):
        with server.connect() as c:
            parent = c.execute("INSERT INTO users(phone,name,password,role) VALUES(?,?,?,'parent')",
                (('049' + uuid.uuid4().hex)[:15], name + '家长', 'x')).lastrowid
            profile = c.execute('INSERT INTO student_profiles(name) VALUES(?)', (name,)).lastrowid
            type_id = c.execute('SELECT id FROM course_types WHERE name=?', (kind,)).fetchone()['id']
            subject_id = c.execute('SELECT id FROM subjects WHERE name=?', (subject,)).fetchone()['id']
            sid = c.execute('''INSERT INTO students(name,course,parent_id,profile_id,balance,subject_id,course_type_id,
                custom_hourly_cents,grade,level_code,archived)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
                (name, subject, parent, profile, balance, subject_id, type_id, hourly, 'Year 6', 'Y6', archived)).lastrowid
            c.commit()
            return sid

    def test_only_the_display_length_is_saved(self):
        sid = self.course('Edward', '新加坡数学')
        other = self.course('Edward', '英语')
        stranger = self.course('Alice', '新加坡数学')
        with server.connect() as c:
            edward_nominal.run(c, os.environ['LESSON_DB'])
            c.commit()
            row = c.execute('SELECT nominal_minutes, balance, custom_hourly_cents FROM students WHERE id=?', (sid,)).fetchone()
            english = c.execute('SELECT nominal_minutes FROM students WHERE id=?', (other,)).fetchone()['nominal_minutes']
            alice = c.execute('SELECT nominal_minutes FROM students WHERE id=?', (stranger,)).fetchone()['nominal_minutes']
            marked = c.execute('SELECT 1 FROM app_meta WHERE key=?', (edward_nominal.KEY,)).fetchone()
        self.assertEqual(row['nominal_minutes'], 90)
        self.assertEqual(row['balance'], 800)
        self.assertEqual(row['custom_hourly_cents'], 10000)
        self.assertIsNone(english)
        self.assertIsNone(alice)
        self.assertIsNotNone(marked)
        with server.connect() as c:
            edward_nominal.run(c, os.environ['LESSON_DB'])
            c.commit()
            again = c.execute('SELECT nominal_minutes, balance FROM students WHERE id=?', (sid,)).fetchone()
        self.assertEqual(again['nominal_minutes'], 90)
        self.assertEqual(again['balance'], 800)


if __name__ == '__main__':
    unittest.main()
