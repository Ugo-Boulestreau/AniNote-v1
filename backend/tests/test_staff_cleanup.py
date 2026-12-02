"""Les crédits exigent une présence et les fiches survivent à leur dernier contexte."""

from note_fixtures import plain_note
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from aninote.models.dossier.documentation import SourceCreateRequest
from aninote.models.note import NoteCreateRequest, NoteStaffLinkRequest
from aninote.models.staff.staff import CreditBase, StaffAttachRequest
from aninote.storage import dossiers, notes, sources, staff
from aninote.storage.database import open_database
from test_staff_storage import populated_staff_dossier, staff_draft


class StaffCleanupTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "cleanup.sqlite3"
        self.original = populated_staff_dossier(self.path, [{"role": "Storyboard"}])
        self.fid = self.original.franchise.id
        self.aid = self.original.anime_entries[0].anime_entry.id
        self.sid = self.original.staff[0].id

    def count(self, table):
        with open_database(self.path) as connection:
            self.assertEqual(connection.execute("PRAGMA foreign_key_check").fetchall(), [])
            return connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    def test_work_in_another_dossier_does_not_preserve_credit_without_staff_membership(self):
        other = dossiers.create_dossier(staff_draft(), path=self.path)
        saved = staff.detach_staff(self.fid, self.sid, path=self.path)
        self.assertEqual(saved.staff, [])
        self.assertEqual(self.count("credits"), 0)
        self.assertEqual(self.count("staff"), 1)
        self.assertEqual(dossiers.get_dossier(other.franchise.id, path=self.path), other)

    def test_deleting_dossier_keeps_shared_anime_and_person_but_removes_unused_credit(self):
        other = dossiers.create_dossier(staff_draft(), path=self.path)
        dossiers.delete_dossier(self.fid, path=self.path)
        self.assertEqual(self.count("credits"), 0)
        self.assertEqual(self.count("staff"), 1)
        self.assertEqual(dossiers.get_dossier(other.franchise.id, path=self.path), other)

    def test_general_documentary_reference_keeps_person_after_last_credit_is_removed(self):
        other = dossiers.create_dossier(staff_draft(), path=self.path)
        source = sources.create_source(other.franchise.id, SourceCreateRequest(title="Article", url="https://example.com/article"), path=self.path)
        note = notes.create_note(other.franchise.id, NoteCreateRequest(source_id=source.id, category="misc", content=plain_note("Mention générale")), path=self.path)
        # L’identité est déjà liée à l’œuvre du premier dossier ; la référence est générale dans l’autre.
        with open_database(self.path) as connection:
            connection.execute("INSERT INTO note_staff_links VALUES (?, ?)", (note.id, self.sid))
        staff.detach_staff(self.fid, self.sid, path=self.path)
        self.assertEqual(self.count("credits"), 0)
        self.assertEqual(self.count("staff"), 1)
        detail = staff.get_staff_detail(self.sid, path=self.path)
        self.assertEqual(detail.notes, [note])
        self.assertEqual(detail.credits, [])
        notes.remove_staff_link(other.franchise.id, note.id, self.sid, path=self.path)
        self.assertEqual(self.count("staff"), 1)
        self.assertEqual(dossiers.get_dossier(other.franchise.id, path=self.path).notes, [note])
        self.assertEqual(self.count("sources"), 1)

    def test_deleting_last_documentary_note_keeps_people(self):
        source = sources.create_source(self.fid, SourceCreateRequest(title="Article", url="https://example.com/article"), path=self.path)
        note = notes.create_note(self.fid, NoteCreateRequest(source_id=source.id, category="misc", content=plain_note("Deux mentions")), path=self.path)
        orphan = notes.add_staff_link(self.fid, note.id, NoteStaffLinkRequest(staff_name="Mention seulement"), path=self.path)
        notes.add_staff_link(self.fid, note.id, NoteStaffLinkRequest(staff_id=self.sid), path=self.path)
        notes.delete_note(self.fid, note.id, path=self.path)
        self.assertEqual(self.count("staff"), 2)
        self.assertEqual(self.count("credits"), 1)
        self.assertEqual(self.count("sources"), 1)
        self.assertEqual(staff.get_staff_detail(orphan.staff.id, path=self.path).notes, [])

    def test_deleting_direct_source_and_note_keeps_people(self):
        source = sources.create_source(self.fid, SourceCreateRequest(title="Article", url="https://example.com/article"), path=self.path)
        note = notes.create_note(self.fid, NoteCreateRequest(category="misc", content=plain_note("Référence directe")), path=self.path)
        with open_database(self.path) as connection:
            source_sid = connection.execute("INSERT INTO staff(name) VALUES ('Source directe') RETURNING id").fetchone()[0]
            note_sid = connection.execute("INSERT INTO staff(name) VALUES ('Note directe') RETURNING id").fetchone()[0]
            connection.execute("UPDATE sources SET staff_id=? WHERE id=?", (source_sid, source.id))
            connection.execute("UPDATE notes SET staff_id=? WHERE id=?", (note_sid, note.id))
        staff.detach_staff(self.fid, self.sid, path=self.path)
        expected = {self.sid, source_sid, note_sid}
        self.assertEqual({person.id for person in staff.list_staff(path=self.path)}, expected)
        sources.delete_source(self.fid, source.id, path=self.path)
        self.assertEqual({person.id for person in staff.list_staff(path=self.path)}, expected)
        notes.delete_note(self.fid, note.id, path=self.path)
        self.assertEqual({person.id for person in staff.list_staff(path=self.path)}, expected)

    def test_removing_last_credit_preserves_person_attached_without_role(self):
        saved = staff.write_credit(self.fid, self.aid, self.sid, None, self.original.credits[0].id, path=self.path)
        self.assertEqual(saved.credits, [])
        self.assertEqual(self.count("staff"), 1)
        self.assertEqual(len(saved.staff_memberships), 1)

    def test_cleanup_failure_rolls_back_detachment_credit_and_note_deletion(self):
        notes.create_note(self.fid, NoteCreateRequest(anime_entry_id=self.aid, staff_id=self.sid, category="staff", content=plain_note("À préserver")), path=self.path)
        before = dossiers.get_dossier(self.fid, path=self.path)
        with open_database(self.path) as connection:
            connection.execute("CREATE TRIGGER reject_credit_cleanup BEFORE DELETE ON credits BEGIN SELECT RAISE(ABORT, 'Échec nettoyage'); END")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "Échec nettoyage"):
            staff.detach_staff(self.fid, self.sid, path=self.path)
        self.assertEqual(dossiers.get_dossier(self.fid, path=self.path), before)
        self.assertEqual(self.count("credits"), 1)
