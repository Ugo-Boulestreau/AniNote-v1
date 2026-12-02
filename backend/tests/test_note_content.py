"""Contrat du document et conservation de la mise en forme dans les contextes."""

from base64 import b64encode
from functools import partial
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx
from PIL import Image
from pydantic import ValidationError

from aninote.main import app
from aninote.models.note import NoteCreateRequest, NoteStaffLinkRequest
from aninote.models.note_content import NoteContent
from aninote.models.dossier.documentation import SourceCreateRequest
from aninote.storage import dossiers, notes, sources, staff
from test_dossier_storage import example_draft
from note_fixtures import plain_note


BOLD_NOTE = {"type": "doc", "content": [{"type": "paragraph", "content": [
    {"type": "text", "text": "  Un "},
    {"type": "text", "text": "passage important", "marks": [{"type": "bold"}]},
    {"type": "hardBreak"}, {"type": "text", "text": "    à relire.  "},
]}]}

FORMATTED_NOTE = {"type": "doc", "content": [
    {"type": "heading", "attrs": {"level": 3}, "content": [{"type": "text", "text": "Mise en scène"}]},
    {"type": "paragraph", "content": [{"type": "text", "text": "Une référence", "marks": [
        {"type": "bold"}, {"type": "textStyle", "attrs": {"color": "rgba(251, 191, 36, 0.5)"}},
        {"type": "link", "attrs": {"href": "https://example.com/article", "target": "_blank", "rel": "noopener noreferrer", "class": None, "title": None}},
    ]}]},
]}


class NoteContentModelTests(unittest.TestCase):
    def test_bold_breaks_and_spaces_are_preserved(self):
        document = NoteContent.model_validate(BOLD_NOTE)
        self.assertEqual(document.model_dump(exclude_defaults=True), BOLD_NOTE)
        self.assertEqual(document.plain_text, "  Un passage important\n    à relire.  ")
        original = "  Paragraphes\n\n    et indentation.\n"
        self.assertEqual(NoteContent.model_validate(plain_note(original)).plain_text, original)

    def test_empty_or_whitespace_documents_are_rejected(self):
        for content in ({"type": "doc", "content": []}, plain_note(" \n\t\u00a0"),
                        {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "hardBreak"}]}]}):
            with self.subTest(content=content), self.assertRaises(ValidationError):
                NoteContent.model_validate(content)

    def test_unknown_structure_and_marks_are_rejected(self):
        invalid = [
            {"type": "doc", "content": [{"type": "image", "attrs": {"src": "https://example.com/image"}}]},
            {"type": "doc", "content": [{"type": "paragraph", "attrs": {"onclick": "alert(1)"}}]},
            {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "x", "marks": [{"type": "unknown"}]}]}]},
            {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "doc", "content": []}]}]},
        ]
        for document in invalid:
            with self.subTest(document=document), self.assertRaises(ValidationError):
                NoteContent.model_validate(document)

    def test_titles_colors_and_links_round_trip_and_normalize_colors(self):
        document = NoteContent.model_validate(FORMATTED_NOTE)
        self.assertEqual(document.plain_text, "Mise en scène\nUne référence")
        serialized = document.model_dump_json(exclude_defaults=True)
        self.assertEqual(NoteContent.model_validate_json(serialized), document)
        self.assertEqual(NoteContent.model_validate(document.model_dump()), document)
        for color, normalized in (
            ("#FBbF24", "#fbbf24"), ("rgb(251, 191, 36)", "#fbbf24"),
            ("red", "red"), ("#fff", "#fff"), ("#11223380", "#11223380"),
            ("rgba(40, 70, 230, 0.5)", "rgba(40, 70, 230, 0.5)"),
            ("hsl(240 80% 50% / 40%)", "hsl(240 80% 50% / 40%)"),
            ("oklch(65% 0.2 250)", "oklch(65% 0.2 250)"),
            ("color(display-p3 1 0.5 0)", "color(display-p3 1 0.5 0)"),
        ):
            node = {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "x", "marks": [{"type": "textStyle", "attrs": {"color": color}}]}]}]}
            self.assertEqual(NoteContent.model_validate(node).content[0].content[0].marks[0].attrs.color, normalized)

    def test_invalid_formatting_is_removed_without_losing_text_or_bold(self):
        invalid_marks = [
            {"type": "link", "attrs": {"href": href}}
            for href in ("javascript:alert(1)", "data:text/html,test", "file:///tmp/a", "/relative", "https://", None)
        ] + [
            {"type": "textStyle", "attrs": {"color": color}}
            for color in ("", "url(image.png)", "red; display: none", "red/* comment */", None)
        ]
        document = plain_note("Texte à garder")
        document["content"][0]["content"][0]["marks"] = [{"type": "bold"}, *invalid_marks]
        result = NoteContent.model_validate(document)
        self.assertEqual(result.plain_text, "Texte à garder")
        self.assertEqual([mark.type for mark in result.content[0].content[0].marks], ["bold"])

    def test_invalid_heading_levels_are_rejected(self):
        for level in (1, 5, 6, "3", 0):
            with self.subTest(level=level), self.assertRaises(ValidationError):
                NoteContent.model_validate({"type": "doc", "content": [{"type": "heading", "attrs": {"level": level}, "content": [{"type": "text", "text": "Titre"}]}]})


class RichNoteStorageTests(unittest.IsolatedAsyncioTestCase):
    async def test_comment_and_anchor_are_saved_together(self):
        comment_id = "7a07ce6d-29bc-4596-8707-57ff200a1079"
        content = plain_note("Animation sur deux")
        text = content["content"][0]["content"][0]
        text["marks"] = [{"type": "comment", "attrs": {"comment_id": comment_id}}, {"type": "bold"}]
        url = f"/dossiers/{self.fid}/notes"
        body = {"category": "misc", "content": content}
        self.assertEqual((await self.api.post(url, json=body)).status_code, 422)
        content["comments"] = [{"id": comment_id, "text": "Un dessin pour deux images."}]
        created = await self.api.post(url, json=body)
        self.assertEqual(created.status_code, 201, created.text)
        note = created.json()
        text["marks"] = []
        self.assertEqual((await self.api.put(f"{url}/{note['id']}", json=body)).status_code, 422)
        self.assertEqual((await self.api.get(f"/dossiers/{self.fid}")).json()["notes"], [note])
        image = BytesIO()
        Image.new("RGB", (2, 2), "blue").save(image, format="PNG")
        png = "data:image/png;base64," + b64encode(image.getvalue()).decode("ascii")
        text["marks"] = [{"type": "comment", "attrs": {"comment_id": comment_id}}]
        content["comments"] = [{"id": comment_id, "images": [png.replace("image/png", "image/jpeg")]}]
        self.assertEqual((await self.api.put(f"{url}/{note['id']}", json=body)).status_code, 422)
        content["comments"][0]["images"] = [png]
        illustrated = await self.api.put(f"{url}/{note['id']}", json=body)
        self.assertEqual(illustrated.status_code, 200, illustrated.text)
        reread = (await self.api.get(f"/dossiers/{self.fid}")).json()["notes"][0]
        self.assertEqual(reread["content"]["comments"], [{"id": comment_id, "text": "", "images": [png]}])
        text["marks"] = []
        content["comments"] = []
        self.assertEqual((await self.api.put(f"{url}/{note['id']}", json=body)).status_code, 200)

    async def test_dossier_revalidates_cached_comment_images(self):
        note_url = f"/dossiers/{self.fid}/notes"
        dossier_url = f"/dossiers/{self.fid}"
        comment_id = "7a07ce6d-29bc-4596-8707-57ff200a1079"
        content = plain_note("Note illustrée")
        content["content"][0]["content"][0]["marks"] = [{"type": "comment", "attrs": {"comment_id": comment_id}}]
        png = BytesIO()
        Image.new("RGB", (2, 2), "blue").save(png, format="PNG")
        data_url = "data:image/png;base64," + b64encode(png.getvalue()).decode("ascii")
        content["comments"] = [{"id": comment_id, "images": [data_url]}]
        body = {"category": "misc", "content": content}
        note = await self.api.post(note_url, json=body)
        self.assertEqual(note.status_code, 201)
        origin = {"Origin": "http://127.0.0.1:3000"}
        first = await self.api.get(dossier_url, headers=origin)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.headers["cache-control"], "private, no-cache")
        self.assertIn(data_url, first.text)
        etag = first.headers["etag"]
        cached = await self.api.get(dossier_url, headers={**origin, "If-None-Match": f'"old", W/{etag}'})
        self.assertEqual(cached.status_code, 304)
        self.assertEqual(cached.headers["etag"], etag)
        self.assertEqual(cached.headers["access-control-allow-origin"], origin["Origin"])
        self.assertEqual(cached.content, b"")

        content["comments"][0]["text"] = "Correction"
        saved = await self.api.put(f"{note_url}/{note.json()['id']}", json=body)
        self.assertEqual(saved.status_code, 200)
        updated = await self.api.get(dossier_url, headers={**origin, "If-None-Match": etag})
        self.assertEqual(updated.status_code, 200)
        self.assertNotEqual(updated.headers["etag"], etag)
        self.assertEqual(updated.json()["notes"], [saved.json()])

    async def asyncSetUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "rich.sqlite3"
        self.dossier = dossiers.create_dossier(example_draft(), path=self.path)
        self.fid = self.dossier.franchise.id
        for module, name in ((notes, "create_note"), (notes, "update_note"), (dossiers, "get_dossier"), (staff, "get_staff_detail")):
            self.enterContext(patch.object(module, name, partial(getattr(module, name), path=self.path)))
        self.api = await self.enterAsyncContext(httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test"))

    async def test_write_read_edit_and_shared_staff_reference_preserve_document(self):
        source = sources.create_source(self.fid, SourceCreateRequest(title="Source", url="https://example.com/"), path=self.path)
        response = await self.api.post(f"/dossiers/{self.fid}/notes", json={"category": "misc", "source_id": source.id, "content": BOLD_NOTE})
        self.assertEqual(response.status_code, 201, response.text)
        created = response.json()
        self.assertNotIn("text", created)
        model = NoteCreateRequest(category="misc", content=BOLD_NOTE)
        self.assertEqual(created["content"], model.content.model_dump())
        assignment = notes.add_staff_link(self.fid, created["id"], NoteStaffLinkRequest(staff_name="Personne mentionnée"), path=self.path)
        detail = (await self.api.get(f"/staff/{assignment.staff.id}")).json()
        self.assertEqual(detail["notes"][0]["content"], created["content"])
        edited = await self.api.put(f"/dossiers/{self.fid}/notes/{created['id']}", json={"category": "misc", "content": plain_note("  Correction\n\n")})
        self.assertEqual(edited.status_code, 200, edited.text)
        reread = (await self.api.get(f"/dossiers/{self.fid}")).json()["notes"][0]
        self.assertEqual(reread, edited.json())
        self.assertEqual(reread["created_at"], created["created_at"])
        self.assertEqual(reread["source_id"], source.id)

    async def test_invalid_or_old_payload_leaves_storage_unchanged(self):
        before = self.path.read_bytes()
        for fields in ({"text": "Ancien format"}, {"content": "<p>HTML</p>"}, {"content": plain_note("\n ")}, {"content": {"type": "doc", "content": [{"type": "script"}]}}):
            response = await self.api.post(f"/dossiers/{self.fid}/notes", json={"category": "misc", **fields})
            self.assertEqual(response.status_code, 422)
        self.assertEqual(self.path.read_bytes(), before)

    async def test_formatted_note_api_preserves_attributes_and_can_return_to_plain_text(self):
        response = await self.api.post(f"/dossiers/{self.fid}/notes", json={"category": "misc", "content": FORMATTED_NOTE})
        self.assertEqual(response.status_code, 201, response.text)
        created = response.json()
        self.assertEqual(created["content"], NoteContent.model_validate(FORMATTED_NOTE).model_dump(mode="json"))
        self.assertEqual((await self.api.get(f"/dossiers/{self.fid}")).json()["notes"][0], created)
        edited = await self.api.put(f"/dossiers/{self.fid}/notes/{created['id']}", json={"category": "misc", "content": plain_note("Texte normal")})
        self.assertEqual(edited.status_code, 200, edited.text)
        document = NoteContent.model_validate(edited.json()["content"])
        self.assertEqual(document.plain_text, "Texte normal")
        self.assertEqual(document.content[0].type, "paragraph")
        self.assertEqual(document.content[0].content[0].marks, [])
