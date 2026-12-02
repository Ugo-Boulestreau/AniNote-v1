"""Parcours HTTP et intégrité des mutations du staff sur base temporaire."""

from note_fixtures import plain_note
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx

from aninote.main import app
from aninote.models.dossier.dossier import DossierCreate
from aninote.models.note import NoteCreateRequest, NoteStaffLinkRequest
from aninote.storage import staff, notes, sources
from aninote.storage.database import open_database
from aninote.storage.dossiers import create_dossier, get_dossier


class StaffApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "staff-api.sqlite3"
        for name in ('list_staff', 'list_staff_gallery', 'get_staff_detail', 'create_staff', 'rename_staff', 'attach_staff', 'detach_staff', 'write_credit', 'update_credit'):
            self.enterContext(patch.object(staff, name, partial(getattr(staff, name), path=self.path)))
        self.enterContext(patch.object(sources, "create_staff_source", partial(sources.create_staff_source, path=self.path)))
        self.dossier = create_dossier(DossierCreate.model_validate({
            'name':'Essai', 'anime_entries':[{'anilist_id':1,'title':'S1'},{'anilist_id':2,'title':'S2'}],
        }), path=self.path)
        self.fid = self.dossier.franchise.id
        self.aid = self.dossier.anime_entries[0].anime_entry.id
        self.base = f'/dossiers/{self.fid}/anime/{self.aid}/staff'
        self.api = await self.enterAsyncContext(httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test'))

    async def attach(self):
        result = await self.api.post(self.base, json={'name':'Animateur fictif'})
        self.assertEqual(result.status_code, 201)
        return result.json()['staff'][0]['id']

    async def test_creation_staff_autonome_puis_ajout_de_source(self):
        source = {"url": "https://example.com/entretien", "title": "Entretien"}
        invalid = await self.api.post("/staff", json={"name": "Invalide", "source": source})
        self.assertEqual(invalid.status_code, 422)
        self.assertEqual((await self.api.get("/staff/gallery")).json(), [])

        people = []
        for name in ("Personne citée", "Personne sans source"):
            created = await self.api.post("/staff", json={"name": name})
            self.assertEqual(created.status_code, 201)
            people.append(created.json()["id"])

        source_url = f"/staff/{people[0]}/sources"
        self.assertEqual((await self.api.get(f"/staff/{people[0]}")).json()["sources"], [])
        self.assertEqual((await self.api.post("/staff/999/sources", json=source)).status_code, 404)
        self.assertEqual((await self.api.post(source_url, json={**source, "url": "invalide"})).status_code, 422)
        saved = await self.api.post(source_url, json=source)
        self.assertEqual(saved.status_code, 201)

        attached = await self.api.post(self.base, json={"staff_id": people[0]})
        self.assertEqual(attached.status_code, 201)
        detached = await self.api.delete(f"{self.base}/{people[0]}")
        self.assertEqual(detached.status_code, 200)
        for staff_id, metadata in zip(people, (source, None), strict=True):
            detail = (await self.api.get(f"/staff/{staff_id}")).json()
            self.assertEqual(detail["dossiers"], [])
            self.assertEqual(detail["credits"], [])
            if metadata:
                [saved_source] = detail["sources"]
                self.assertEqual(saved_source, saved.json())
                self.assertEqual(saved_source["url"], metadata["url"])
                self.assertEqual(saved_source["title"], metadata["title"])
                self.assertIsNone(saved_source["franchise_id"])
                self.assertIsNone(saved_source["anime_entry_id"])
                self.assertEqual(saved_source["staff_id"], staff_id)
            else:
                self.assertEqual(detail["sources"], [])
        self.assertEqual({person["id"] for person in (await self.api.get("/staff/gallery")).json()}, set(people))

    async def test_ajout_reutilisation_renommage_et_validations(self):
        sid = await self.attach()
        self.assertEqual((await self.api.post(self.base, json={'staff_id':sid})).status_code, 409)
        self.assertEqual((await self.api.post(self.base, json={'staff_id':999})).status_code, 404)
        for body in ({}, {'name':' '}, {'name':'A','staff_id':sid}):
            self.assertEqual((await self.api.post(self.base, json=body)).status_code, 422)
        result = await self.api.put(f'/staff/{sid}', json={'name':'Nom corrigé'})
        self.assertEqual(result.status_code, 200)
        self.assertEqual((await self.api.get('/staff', params={'q':'corrigé'})).json()[0]['name'], 'Nom corrigé')
        second_id = self.dossier.anime_entries[1].anime_entry.id
        result = await self.api.post(f'/dossiers/{self.fid}/anime/{second_id}/staff', json={'staff_id':sid})
        self.assertEqual(len(result.json()['staff_memberships']), 2)
        self.assertEqual((await self.api.post('/dossiers/999/anime/999/staff', json={'name':'Ne pas créer'})).status_code, 404)
        self.assertEqual(len((await self.api.get('/staff')).json()), 1)

    async def test_credits_partages_edition_portees_et_suppression(self):
        sid = await self.attach()
        base = f'{self.base}/{sid}/credits'
        payload = {'role':'Storyboard', 'scope':'episodes','episode_numbers':[3,1,2,2]}
        created = await self.api.post(base, json=payload)
        self.assertEqual(created.status_code, 201)
        credit = created.json()['credits'][0]
        self.assertEqual(credit['episode_numbers'], [1,2,3])
        other = create_dossier(DossierCreate.model_validate({'name':'Autre','anime_entries':[{'anilist_id':1,'title':'S1'}]}), path=self.path)
        self.assertEqual(other.staff, [])
        attached = await self.api.post(f'/dossiers/{other.franchise.id}/anime/{self.aid}/staff',json={'staff_id':sid})
        self.assertEqual(attached.status_code, 201)
        edited = await self.api.put(f"{base}/{credit['id']}", json={'role':'Storyboard','scope':'episodes','episode_numbers':[4,0,4]})
        self.assertEqual(edited.status_code, 200)
        shared_credit = get_dossier(other.franchise.id, path=self.path).credits[0]
        self.assertEqual(edited.json(), shared_credit.model_dump(mode="json"))
        self.assertEqual(shared_credit.id, credit['id'])
        self.assertEqual(shared_credit.episode_numbers, [0,4])
        with open_database(self.path) as connection:
            self.assertEqual(connection.execute('SELECT episode_numbers FROM credits').fetchone()[0], '[0, 4]')
        edited = await self.api.put(f"{base}/{credit['id']}", json={'scope':'anime'})
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(edited.json()['episode_numbers'], [])
        edited = await self.api.put(f"{base}/{credit['id']}", json={'role':'Rôle libre','scope':'sequence','sequence_label':'Opening 2'})
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(edited.json()['episode_numbers'], [])
        self.assertEqual(get_dossier(other.franchise.id,path=self.path).credits[0].sequence_label,'Opening 2')
        self.assertEqual((await self.api.put(f"{base}/{credit['id']}",json={'scope':'episodes'})).status_code,422)
        self.assertEqual((await self.api.put(f'{base}/999', json={'role':'Storyboard'})).status_code, 404)
        changed_reference = await self.api.put(f"{base}/{credit['id']}", json={'provider':'catalogue','external_reference':'1'})
        self.assertEqual(changed_reference.status_code, 409)
        self.assertEqual((await self.api.delete(f'{base}/999')).status_code,404)
        self.assertEqual((await self.api.delete(f"{base}/{credit['id']}")).status_code,200)
        self.assertEqual(get_dossier(other.franchise.id,path=self.path).credits,[])

    async def test_retrait_supprime_note_personnelle_et_detache_sans_effacer_document(self):
        sid = await self.attach()
        second_id = self.dossier.anime_entries[1].anime_entry.id
        await self.api.post(f'/dossiers/{self.fid}/anime/{second_id}/staff',json={'staff_id':sid})
        await self.api.post(f'{self.base}/{sid}/credits',json={'role':'Animation clé'})
        with open_database(self.path) as connection:
            source_id = connection.execute("INSERT INTO sources(franchise_id,anime_entry_id,url,title) VALUES (?,?,'https://example.com','Source') RETURNING id",(self.fid,self.aid)).fetchone()[0]
        documentary = notes.create_note(self.fid,NoteCreateRequest(source_id=source_id,category='misc',content=plain_note('À conserver')),path=self.path)
        notes.add_staff_link(self.fid,documentary.id,NoteStaffLinkRequest(staff_id=sid),path=self.path)
        for aid in (self.aid,second_id):
            notes.create_note(self.fid,NoteCreateRequest(anime_entry_id=aid,staff_id=sid,category='staff',content=plain_note('Personnelle')),path=self.path)
        result = await self.api.delete(f'{self.base}/{sid}')
        self.assertEqual(result.status_code,200)
        self.assertEqual(len(result.json()['notes']),2)
        self.assertEqual(result.json()['note_staff_links'],[])
        self.assertEqual(len(result.json()['staff_memberships']),1)
        result = await self.api.delete(f'/dossiers/{self.fid}/staff/{sid}')
        self.assertEqual(result.status_code,200)
        self.assertEqual([note['content'] for note in result.json()['notes']],
                         [NoteCreateRequest(category='misc', content=plain_note('À conserver')).content.model_dump()])
        self.assertEqual(result.json()['staff'],[])
        with open_database(self.path) as connection:
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM credits').fetchone()[0],0)
            self.assertEqual(connection.execute('SELECT id FROM staff').fetchone()[0], sid)

    async def test_erreur_annule_retrait_et_protege_autres_contextes(self):
        sid = await self.attach()
        before = get_dossier(self.fid,path=self.path)
        with patch('aninote.storage.staff.touch_dossier', side_effect=RuntimeError('Échec simulé')):
            with self.assertRaises(RuntimeError):
                await self.api.delete(f'{self.base}/{sid}')
        self.assertEqual(get_dossier(self.fid,path=self.path),before)
        self.assertEqual((await self.api.delete(f'/dossiers/999/staff/{sid}')).status_code,404)
        self.assertEqual((await self.api.post(f'/dossiers/{self.fid}/anime/999/staff/{sid}/credits',json={'role':'X'})).status_code,404)

    async def test_references_import_et_homonymes_ne_sont_pas_fusionnes(self):
        sid = await self.attach()
        duplicate_name = await self.api.post(self.base,json={'name':'Animateur fictif'})
        self.assertEqual(len(duplicate_name.json()['staff']),2)
        base = f'{self.base}/{sid}/credits'
        payload = {'role':'Storyboard','provider':'test','external_reference':'credit-1'}
        result = await self.api.post(base,json=payload)
        cid = result.json()['credits'][0]['id']
        self.assertEqual((await self.api.post(base,json=payload)).status_code,409)
        self.assertEqual((await self.api.put(f'{base}/{cid}',json={**payload,'external_reference':'autre'})).status_code,409)
        self.assertEqual((await self.api.put(f'{base}/{cid}',json={**payload,'role':'Animation clé'})).status_code,200)
        saved = get_dossier(self.fid,path=self.path).credits[0]
        self.assertEqual(saved.external_reference,'credit-1')
        self.assertEqual(saved.role,'Animation clé')
