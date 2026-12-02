"""Crée la bibliothèque locale de démonstration sans fournisseur externe."""

from datetime import date
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw

from aninote.models.anilist import AnimeDetail, AnimeTitle
from aninote.models.anime.anime import AnimeEntryBase
from aninote.models.dossier.documentation import (
    AnimeDocumentationStatusRequest,
    DocumentationStatus,
    SourceCategory,
    SourceCreateRequest,
    SourcePreview,
)
from aninote.models.dossier.dossier import DossierCreate
from aninote.models.note import NoteBase, NoteCategory, NoteCreateRequest, NoteStaffLinkRequest
from aninote.models.note_content import NoteContent, NoteParagraph, NoteText
from aninote.models.staff.staff import CreditBase, CreditScope, StaffAttachRequest
from aninote.storage import dossiers, notes, sources, staff, staff_notes
from aninote.storage.cover_images import save_cover_file
from aninote.storage.database import DEFAULT_DATABASE_PATH


def plain_note(text: str) -> NoteContent:
    return NoteContent(type="doc", content=[
        NoteParagraph(type="paragraph", content=[NoteText(type="text", text=text)]),
    ])


def cover_art(background: str, accent: str, silhouette: str) -> bytes:
    image = Image.new("RGB", (320, 480), background)
    draw = ImageDraw.Draw(image)
    draw.ellipse((121, 65, 257, 201), fill=accent)
    draw.polygon([(0, 319), (89, 180), (215, 337), (320, 242), (320, 480), (0, 480)], fill=silhouette)
    draw.polygon([(0, 388), (146, 307), (320, 402), (320, 480), (0, 480)], fill=background)
    with BytesIO() as output:
        image.save(output, format="PNG")
        return output.getvalue()


def populate(path: Path) -> None:
    # Les identifiants sont fictifs et les fiches sont déjà présentes en base.
    # Ouvrir un onglet n'a donc pas besoin de charger son détail chez AniList.
    groups = [
        ("Les Veilleurs de brume", ("#183946", "#e7b27b", "#406878"), [
            ("Les Veilleurs de brume", "TV", 2024, "FALL", "FINISHED", 12, DocumentationStatus.DOCUMENTED),
            ("Les Veilleurs de brume — Saison 2", "TV", 2025, "SPRING", "FINISHED", 12, DocumentationStatus.IN_PROGRESS),
        ]),
        ("Atlas des lucioles", ("#30274b", "#edb987", "#645183"), [
            ("Atlas des lucioles", "MOVIE", 2025, "WINTER", "FINISHED", 1, DocumentationStatus.DOCUMENTED),
        ]),
        ("Radio Minuit", ("#213638", "#9bc4a3", "#476763"), [
            ("Radio Minuit", "TV", 2026, "FALL", "RELEASING", None, DocumentationStatus.TODO),
        ]),
    ]
    next_catalog_id = 2_147_480_001
    created = []
    for name, palette, works in groups:
        entries = []
        for title, format_, *_ in works:
            entries.append(AnimeEntryBase(anilist_id=next_catalog_id, title=title, format=format_))
            next_catalog_id += 1
        dossier = dossiers.create_dossier(DossierCreate(name=name, anime_entries=entries), path=path)
        franchise_id = dossier.franchise.id
        cover = save_cover_file(cover_art(*palette), franchise_id, path)
        dossiers.set_dossier_cover(franchise_id, cover, path=path)
        for included, (_, _, year, season, status, episodes, documentation) in zip(dossier.anime_entries, works, strict=True):
            entry = included.anime_entry
            dossiers.save_anime_details(franchise_id, entry.id, AnimeDetail(
                anilist_id=entry.anilist_id,
                title=AnimeTitle(romaji=entry.title, english=None, native=None),
                format=entry.format, year=year, season=season, status=status, episodes=episodes,
                genres=["Drama", "Fantasy"], studios=["Atelier des Nuages"],
            ), path=path)
            dossiers.set_anime_documentation_status(franchise_id, entry.id, AnimeDocumentationStatusRequest(
                documentation_status=documentation,
            ), path=path)
        created.append(dossier)

    veilleurs, atlas, _ = created
    franchise_id = veilleurs.franchise.id
    first, second = (included.anime_entry.id for included in veilleurs.anime_entries)
    atlas_id = atlas.franchise.id
    film_id = atlas.anime_entries[0].anime_entry.id

    linked = staff.attach_staff(franchise_id, first, StaffAttachRequest(name="Lou Ardent"), path=path)
    lou_id = linked.staff[0].id
    staff.attach_staff(franchise_id, second, StaffAttachRequest(staff_id=lou_id), path=path)
    staff.attach_staff(atlas_id, film_id, StaffAttachRequest(staff_id=lou_id), path=path)
    linked = staff.attach_staff(franchise_id, second, StaffAttachRequest(name="Mina Solès"), path=path)
    mina_id = next(member.id for member in linked.staff if member.name == "Mina Solès")

    staff.write_credit(franchise_id, first, lou_id, CreditBase(role="Direction artistique"), path=path)
    staff.write_credit(franchise_id, second, lou_id, CreditBase(
        role="Storyboard", scope=CreditScope.EPISODES, episode_numbers=[1, 2, 3],
    ), path=path)
    staff.write_credit(franchise_id, second, mina_id, CreditBase(
        role="Animation clé", scope=CreditScope.SEQUENCE, sequence_label="Opening",
    ), path=path)
    staff.write_credit(atlas_id, film_id, lou_id, CreditBase(role="Décors"), path=path)

    notes.create_note(franchise_id, NoteCreateRequest(category=NoteCategory.MISC, content=plain_note(
        "Comparer les décors du port entre les deux saisons. Relever les scènes où la brume masque la ligne d’horizon.",
    )), path=path)
    notes.create_note(franchise_id, NoteCreateRequest(
        category=NoteCategory.STAFF, anime_entry_id=second, staff_id=lou_id,
        content=plain_note("Comparer la composition des plans d’ouverture dans les épisodes 1 et 3."),
    ), path=path)
    staff_notes.save_staff_note(lou_id, NoteBase(category=NoteCategory.MISC, content=plain_note(
        "Repérer les motifs communs entre les décors d’Atlas et ceux des Veilleurs.",
    )), path=path)

    url = "https://example.com/#carnet-de-layout"
    source = sources.create_source(franchise_id, SourceCreateRequest(
        url=url, title="Carnet de layout — le port en trois plans", anime_entry_id=second,
        category=SourceCategory.ARTICLE, source_theme="Mise en scène", published_on=date(2025, 4, 18),
        preview=SourcePreview(url=url, site_name="Carnet de démonstration",
                              description="Trois compositions pour accompagner la traversée du quai."),
    ), path=path)
    sources.set_source_read_status(franchise_id, source.id, True, path=path)
    sources.create_source(franchise_id, SourceCreateRequest(
        url="https://example.com/#entretien-decors", title="Entretien sur la couleur des décors",
        anime_entry_id=second, category=SourceCategory.INTERVIEW, source_theme="Direction artistique",
    ), path=path)
    sources.create_source(franchise_id, SourceCreateRequest(
        url="https://example.com/#reperes", title="Repères pour comparer les deux saisons",
        category=SourceCategory.ARTICLE, source_theme="Narration",
    ), path=path)

    comment_id = "e0fda95f-f9e3-4e29-9cfa-acf56af85a49"
    content = NoteContent.model_validate({
        "type": "doc",
        "content": [
            {"type": "heading", "attrs": {"level": 3}, "content": [{"type": "text", "text": "Traversée du quai"}]},
            {"type": "paragraph", "content": [
                {"type": "text", "text": "Le "},
                {"type": "text", "text": "contre-jour", "marks": [
                    {"type": "bold"}, {"type": "comment", "attrs": {"comment_id": comment_id}},
                ]},
                {"type": "text", "text": " détache la silhouette du décor avant le changement de plan."},
            ]},
        ],
        "comments": [{"id": comment_id, "text": "Ici, la lumière vient de derrière le personnage."}],
    })
    note = notes.create_note(franchise_id, NoteCreateRequest(
        category=NoteCategory.ANIMATION, source_id=source.id, content=content,
    ), path=path)
    notes.add_staff_link(franchise_id, note.id, NoteStaffLinkRequest(staff_id=lou_id), path=path)


def create_demo(directory: Path) -> Path:
    if directory.exists() or directory.is_symlink():
        raise FileExistsError(f"Le dossier {directory} existe déjà. Son contenu a été conservé.")
    directory.parent.mkdir(parents=True, exist_ok=True)
    # Préparer la base et les couvertures ensemble avant de les rendre accessibles.
    with TemporaryDirectory(dir=directory.parent) as temporary:
        staged_database = Path(temporary) / DEFAULT_DATABASE_PATH
        populate(staged_database)
        directory.mkdir()
        try:
            staged_database.parent.rename(directory / DEFAULT_DATABASE_PATH.parent)
        except OSError:
            directory.rmdir()
            raise
    return directory / DEFAULT_DATABASE_PATH


if __name__ == "__main__":
    project = Path(__file__).resolve().parents[2]
    try:
        database = create_demo(project / "data" / "demo")
    except FileExistsError as error:
        raise SystemExit(str(error)) from error
    print(f"Bibliothèque de démonstration créée : {database}")
