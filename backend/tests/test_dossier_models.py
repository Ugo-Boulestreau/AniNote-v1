"""Règles du dossier et des crédits, avec des données exclusivement fictives."""

import unittest

from note_fixtures import plain_note
from pydantic import ValidationError

from aninote.models.dossier.documentation import SourceBase
from aninote.models.dossier.dossier import Dossier, DossierCreate
from aninote.models.note import Note, NoteCreateRequest
from aninote.models.staff.staff import Credit, CreditBase, Staff


DATES = {
    "created_at": "2026-11-08T12:00:00Z",
    "updated_at": "2026-11-08T12:00:00Z",
}


def dossier_essai() -> dict:
    return {
        "franchise": {
            "id": 1, "name": "Franchise d'essai", "root_anilist_id": 9999, **DATES,
        },
        "anime_entries": [{
            "anime_entry": {"id": 1, "anilist_id": 1001, "title": "Œuvre fictive"},
            "position": 0,
        }],
        "staff": [{"id": 1, "name": "Personne fictive"}],
    }


class DossierModelTests(unittest.TestCase):
    def test_creation_limitee_au_nom_origine_et_oeuvres(self):
        body = {"name": "Essai", "root_anilist_id": 9999, "anime_entries": [{"anilist_id": 1, "title": "Saison"}]}
        self.assertEqual(set(DossierCreate.model_fields), {"name", "root_anilist_id", "default_cover_image", "anime_entries"})
        DossierCreate.model_validate(body)
        cover = "https://s4.anilist.co/file/anilistcdn/media/anime/cover/large/test.jpg"
        self.assertEqual(str(DossierCreate.model_validate({**body, "default_cover_image": cover}).default_cover_image), cover)
        for invalid_cover in (
            "https://example.com/cover.jpg",
            "http://s4.anilist.co/file/anilistcdn/media/anime/cover/large/test.jpg",
            "https://s4.anilist.co/file/anilistcdn/media/anime/banner/test.jpg",
        ):
            with self.subTest(cover=invalid_cover), self.assertRaises(ValidationError):
                DossierCreate.model_validate({**body, "default_cover_image": invalid_cover})
        for field in ("staff", "credits", "sources", "notes", "staff_memberships"):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                DossierCreate.model_validate({**body, field: []})
        for entries in ([], body["anime_entries"] * 2):
            with self.subTest(entries=entries), self.assertRaises(ValidationError):
                DossierCreate.model_validate({**body, "anime_entries": entries})

    def test_source_separe_provenance_type_et_date_de_publication(self):
        source = SourceBase(
            url="https://x.com/example/status/123", title="Fil saisi à la main",
            platform="x", category="interview", published_on="2026-11-10",
        )
        self.assertEqual(source.published_on.isoformat(), "2026-11-10")
        for field, value in (("published_on", "2026-02-30"), ("category", "unknown")):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                SourceBase.model_validate({**source.model_dump(), field: value})
        with self.assertRaises(ValidationError):
            SourceBase.model_validate({**source.model_dump(), "source_theme": "  "})

    def test_note_documentaire_reutilisee_sans_note_personnelle_staff(self):
        data = dossier_essai()
        data["staff"].append({"id": 2, "name": "Autre personne"})
        data["sources"] = [{
            "id": 1, "franchise_id": 1, "url": "https://example.com/fil",
            "title": "Fil", **DATES,
        }]
        data["notes"] = [{
            "id": 1, "franchise_id": 1, "source_id": 1,
            "category": "animation", "content": plain_note("Une seule copie du texte"), **DATES,
        }]
        data["note_staff_links"] = [{"note_id": 1, "staff_id": staff_id} for staff_id in (1, 2)]
        dossier = Dossier.model_validate(data)
        self.assertEqual(len(dossier.notes), 1)
        self.assertEqual(len(dossier.note_staff_links), 2)
        self.assertIsNone(dossier.notes[0].anime_entry_id)  # Contexte général du dossier.
        data["note_staff_links"].append({"note_id": 1, "staff_id": 1})
        with self.assertRaisesRegex(ValidationError, "qu'une fois"):
            Dossier.model_validate(data)
        data["note_staff_links"].pop()
        data["notes"][0]["source_id"] = None
        with self.assertRaisesRegex(ValidationError, "documentaire"):
            Dossier.model_validate(data)

    def test_une_oeuvre_suffit_independamment_de_la_racine(self):
        donnees = dossier_essai()
        dossier = Dossier.model_validate(donnees)
        self.assertEqual(len(dossier.anime_entries), 1)
        self.assertNotEqual(
            dossier.franchise.root_anilist_id, dossier.anime_entries[0].anime_entry.anilist_id
        )
        donnees["anime_entries"] = []
        with self.assertRaises(ValidationError):
            Dossier.model_validate(donnees)

    def test_note_categorisee_conserve_le_texte_et_verifie_son_rattachement(self):
        donnees = dossier_essai()
        texte = "  Extrait saisi à la main\n    avec son indentation.\n"
        note = {
            "id": 1, "franchise_id": 1, "anime_entry_id": 1,
            "category": "interview", "content": plain_note(texte), **DATES,
        }
        donnees["notes"] = [note]
        self.assertEqual(Dossier.model_validate(donnees).notes[0].content.plain_text, texte)
        note["anime_entry_id"] = 2
        with self.assertRaisesRegex(ValidationError, "incluse"):
            Dossier.model_validate(donnees)
        with self.assertRaisesRegex(ValidationError, "personne"):
            Note.model_validate({**note, "category": "staff"})
        with self.assertRaisesRegex(ValidationError, "category"):
            Note.model_validate({**note, "category": "histoire"})
        with self.assertRaisesRegex(ValidationError, "doit contenir du texte"):
            NoteCreateRequest(category="interview", content=plain_note("\u00a0"))

    def test_role_modifiable_et_reference_externe_facultative(self):
        member = Staff(id=1, name="Personne fictive sans identifiant AniList")
        self.assertIsNone(member.anilist_id)
        fields = {
            "id": 1, "anime_entry_id": 1, "staff_id": member.id, "role": "Director", **DATES,
        }
        self.assertIsNone(Credit.model_validate(fields).provider)
        with self.assertRaisesRegex(ValidationError, "fournisseur"):
            Credit.model_validate({**fields, "external_reference": "credit-essai-1"})
        with self.assertRaisesRegex(ValidationError, "fournisseur"):
            CreditBase(external_reference="credit-essai-1")
        credit = Credit.model_validate({
            **fields, "provider": "catalogue_fictif", "external_reference": "credit-essai-1",
        })
        edited = Credit.model_validate({**credit.model_dump(), "role": "Réalisation"})
        self.assertEqual(edited.role, "Réalisation")
        self.assertEqual(edited.provider, credit.provider)
        self.assertEqual(edited.external_reference, credit.external_reference)


if __name__ == "__main__":
    unittest.main()
