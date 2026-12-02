"""Notes générales : contenu, isolation et conservation des identités."""

from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx

from aninote.main import app
from aninote.models.dossier.dossier import DossierCreate
from aninote.models.staff.staff import StaffAttachRequest
from aninote.storage import dossiers, staff, staff_notes
from note_fixtures import plain_note


class StaffNoteTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "staff-notes.sqlite3"
        dossier = dossiers.create_dossier(DossierCreate(name="Essai", anime_entries=[
            {"anilist_id": 1001, "title": "Œuvre"},
        ]), path=self.path)
        self.fid = dossier.franchise.id
        aid = dossier.anime_entries[0].anime_entry.id
        for name in ("Personne", "Autre personne"):
            dossier = staff.attach_staff(self.fid, aid, StaffAttachRequest(name=name), path=self.path)
        self.sid, self.other_sid = [member.id for member in dossier.staff]
        for module, name in ((staff_notes, "save_staff_note"), (staff_notes, "delete_staff_note"),
                             (staff, "get_staff_detail")):
            self.enterContext(patch.object(module, name, partial(getattr(module, name), path=self.path)))
        self.api = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test",
        ))
        self.url = f"/staff/{self.sid}/notes"
        self.body = {"category": "misc", "content": plain_note("  Réflexion générale\n")}

    async def test_create_read_update_and_delete_without_affecting_dossier(self):
        before = dossiers.get_dossier(self.fid, path=self.path)
        response = await self.api.post(self.url, json=self.body)
        self.assertEqual(response.status_code, 201, response.text)
        note = response.json()
        self.assertEqual(note["staff_id"], self.sid)
        self.assertNotIn("franchise_id", note)
        detail = (await self.api.get(f"/staff/{self.sid}")).json()
        self.assertEqual(detail["general_notes"], [note])
        self.assertEqual(detail["notes"], [])
        other = (await self.api.get(f"/staff/{self.other_sid}")).json()
        self.assertEqual(other["general_notes"], [])
        edited = await self.api.put(f'{self.url}/{note["id"]}', json={
            **self.body, "content": {"type": "doc", "content": [
                {"type": "heading", "attrs": {"level": 3}, "content": [{"type": "text", "text": "Analyse"}]},
                {"type": "paragraph", "content": [{"type": "text", "text": "Important", "marks": [{"type": "bold"}]}]},
            ]},
        })
        self.assertEqual(edited.status_code, 200, edited.text)
        self.assertEqual(edited.json()["created_at"], note["created_at"])
        self.assertEqual((await self.api.get(f"/staff/{self.sid}")).json()["general_notes"], [edited.json()])
        self.assertEqual(dossiers.get_dossier(self.fid, path=self.path), before)
        self.assertEqual((await self.api.delete(f'{self.url}/{note["id"]}')).status_code, 204)
        self.assertEqual((await self.api.get(f"/staff/{self.sid}")).json()["general_notes"], [])

    async def test_wrong_person_missing_note_and_invalid_content_do_not_write(self):
        note = (await self.api.post(self.url, json=self.body)).json()
        before = self.path.read_bytes()
        for method in ("PUT", "DELETE"):
            response = await self.api.request(method, f'/staff/{self.other_sid}/notes/{note["id"]}',
                                              **({"json": self.body} if method == "PUT" else {}))
            self.assertEqual(response.status_code, 404)
        self.assertEqual((await self.api.post('/staff/9999/notes', json=self.body)).status_code, 404)
        for body in ({**self.body, "content": plain_note(" \n")}, {**self.body, "franchise_id": self.fid}):
            self.assertEqual((await self.api.post(self.url, json=body)).status_code, 422)
        self.assertEqual(self.path.read_bytes(), before)

    async def test_person_survives_deleting_dossier_and_last_note(self):
        first = (await self.api.post(self.url, json=self.body)).json()
        second = (await self.api.post(self.url, json=self.body)).json()
        dossiers.delete_dossier(self.fid, path=self.path)
        detail = (await self.api.get(f"/staff/{self.sid}")).json()
        self.assertEqual(len(detail["general_notes"]), 2)
        self.assertEqual(detail["dossiers"], [])
        self.assertEqual(detail["credits"], [])
        await self.api.delete(f'{self.url}/{first["id"]}')
        self.assertEqual((await self.api.get(f"/staff/{self.sid}")).status_code, 200)
        await self.api.delete(f'{self.url}/{second["id"]}')
        remaining = await self.api.get(f"/staff/{self.sid}")
        self.assertEqual(remaining.status_code, 200)
        self.assertEqual(remaining.json()["general_notes"], [])
