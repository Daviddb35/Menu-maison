from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass

from .models import DishOut, ShoppingCategory, ShoppingItem

CATEGORY_ORDER: list[tuple[str, str]] = [
    ("viandes", "Boucherie, Volaille & Poissonnerie"),
    ("legumes", "Fruits & Légumes"),
    ("feculents", "Féculents & Pains"),
    ("cremerie", "Crèmerie, Œufs & Fromages"),
    ("epicerie", "Sauces & Épicerie"),
]


def _normalize(text: str) -> str:
    cleaned = text.replace("’", "'").replace("œ", "oe").replace("Œ", "oe")
    decomposed = unicodedata.normalize("NFKD", cleaned.lower())
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", stripped).strip()


def _compile_rx(pattern: str) -> re.Pattern[str]:
    return re.compile(rf"\b(?:{pattern})\b")


@dataclass(frozen=True)
class IngredientSpec:
    key: str
    name: str
    category: str
    per_portion: float
    unit: str  # 'g', 'ml', 'piece', 'oeuf', 'tranche', 'pate', 'baguette', 'botte', 'escalope', 'steak', 'cote', 'saucisse', 'galette', 'tortilla', 'naan'
    pattern: re.Pattern[str]
    skip_if_keys: tuple[str, ...] = ()


# Order matters within each category: specific matches come before generic ones.
_MEAT_RULES: list[IngredientSpec] = [
    IngredientSpec(
        "poulet_roti",
        "Poulet entier à rôtir",
        "viandes",
        0.25,
        "piece",
        _compile_rx(r"poulet roti"),
    ),
    IngredientSpec(
        "cuisses_poulet",
        "Hauts de cuisse / cuisses de poulet",
        "viandes",
        1.0,
        "piece",
        _compile_rx(r"hauts? de cuisses?|cuisses? de poulet"),
    ),
    IngredientSpec(
        "cordon_bleu",
        "Cordons bleus",
        "viandes",
        1.0,
        "piece",
        _compile_rx(r"cordons? bleus?"),
    ),
    IngredientSpec(
        "nuggets_poulet",
        "Filets de poulet (nuggets maison)",
        "viandes",
        110.0,
        "g",
        _compile_rx(r"nuggets?"),
    ),
    IngredientSpec(
        "escalope_dinde",
        "Escalopes de dinde / volaille",
        "viandes",
        1.0,
        "escalope",
        _compile_rx(r"escalopes?"),
    ),
    IngredientSpec(
        "dinde",
        "Émincé / filets de dinde",
        "viandes",
        130.0,
        "g",
        _compile_rx(r"dinde"),
        skip_if_keys=("escalope_dinde",),
    ),
    IngredientSpec(
        "poulet",
        "Blancs / filets de poulet",
        "viandes",
        130.0,
        "g",
        _compile_rx(r"poulet|volaille"),
        skip_if_keys=("poulet_roti", "cuisses_poulet", "cordon_bleu", "nuggets_poulet", "escalope_dinde"),
    ),
    IngredientSpec(
        "steak_hache",
        "Steaks hachés",
        "viandes",
        1.0,
        "steak",
        _compile_rx(r"steaks? haches?|steaks?"),
    ),
    IngredientSpec(
        "boeuf_mijoter",
        "Bœuf à mijoter (bourguignon / pot-au-feu)",
        "viandes",
        150.0,
        "g",
        _compile_rx(r"bourguignon|pot[- ]au[- ]feu"),
    ),
    IngredientSpec(
        "viande_hachee",
        "Viande hachée de bœuf",
        "viandes",
        125.0,
        "g",
        _compile_rx(r"bolognaises?|hachis parmentier|chili con carne|boulettes? de boeuf|tomates? farcies?|courgettes? farcies?"),
    ),
    IngredientSpec(
        "boeuf",
        "Bœuf (émincé / sauté)",
        "viandes",
        135.0,
        "g",
        _compile_rx(r"boeuf|parmentier de boeuf"),
        skip_if_keys=("steak_hache", "boeuf_mijoter", "viande_hachee"),
    ),
    IngredientSpec(
        "filet_mignon",
        "Filet mignon de porc",
        "viandes",
        135.0,
        "g",
        _compile_rx(r"filet mignon"),
    ),
    IngredientSpec(
        "roti_porc",
        "Rôti de porc",
        "viandes",
        140.0,
        "g",
        _compile_rx(r"roti de porc"),
    ),
    IngredientSpec(
        "cotes_porc",
        "Côtes de porc",
        "viandes",
        1.0,
        "cote",
        _compile_rx(r"cotes? de porc"),
    ),
    IngredientSpec(
        "porc_saute",
        "Sauté de porc",
        "viandes",
        135.0,
        "g",
        _compile_rx(r"saute de porc|porc"),
        skip_if_keys=("filet_mignon", "roti_porc", "cotes_porc"),
    ),
    IngredientSpec(
        "knacki",
        "Saucisses type Knacki",
        "viandes",
        1.5,
        "piece",
        _compile_rx(r"knackis?"),
    ),
    IngredientSpec(
        "saucisses",
        "Saucisses (Toulouse / fumées)",
        "viandes",
        1.0,
        "saucisse",
        _compile_rx(r"saucisses?|rougail"),
    ),
    IngredientSpec(
        "lardons",
        "Lardons fumés / nature",
        "viandes",
        50.0,
        "g",
        _compile_rx(r"lardons?|quiche lorraine|carbonara"),
    ),
    IngredientSpec(
        "jambon",
        "Jambon blanc (tranches)",
        "viandes",
        1.0,
        "tranche",
        _compile_rx(r"jambon|croque[- ]monsieur|galettes? completes?|cordons? bleus?"),
    ),
    IngredientSpec(
        "chorizo",
        "Chorizo doux",
        "viandes",
        40.0,
        "g",
        _compile_rx(r"chorizo"),
    ),
    IngredientSpec(
        "bacon",
        "Bacon / allumettes",
        "viandes",
        40.0,
        "g",
        _compile_rx(r"bacon"),
    ),
    IngredientSpec(
        "saumon",
        "Pavés / filets de saumon",
        "viandes",
        135.0,
        "g",
        _compile_rx(r"saumons?"),
    ),
    IngredientSpec(
        "cabillaud",
        "Dos / filets de cabillaud",
        "viandes",
        140.0,
        "g",
        _compile_rx(r"cabillauds?"),
    ),
    IngredientSpec(
        "colin",
        "Filets de colin / lieu / merlu",
        "viandes",
        140.0,
        "g",
        _compile_rx(r"colins?|lieux?|merlus?"),
    ),
    IngredientSpec(
        "thon",
        "Thon",
        "viandes",
        90.0,
        "g",
        _compile_rx(r"thons?"),
    ),
    IngredientSpec(
        "crevettes",
        "Crevettes décortiquées",
        "viandes",
        120.0,
        "g",
        _compile_rx(r"crevettes?"),
    ),
    IngredientSpec(
        "truite",
        "Filets de truite",
        "viandes",
        140.0,
        "g",
        _compile_rx(r"truites?"),
    ),
    IngredientSpec(
        "poisson_generique",
        "Filets de poisson (bar / dorade / poisson blanc)",
        "viandes",
        140.0,
        "g",
        _compile_rx(r"poissons?|bar|dorades?|daurades?"),
        skip_if_keys=("saumon", "cabillaud", "colin", "thon", "crevettes", "truite"),
    ),
]

_VEGGIE_RULES: list[IngredientSpec] = [
    IngredientSpec(
        "butternut",
        "Courge butternut",
        "legumes",
        0.25,
        "piece",
        _compile_rx(r"butternut"),
    ),
    IngredientSpec(
        "potimarron",
        "Potimarron",
        "legumes",
        0.25,
        "piece",
        _compile_rx(r"potimarron"),
    ),
    IngredientSpec(
        "chou_fleur",
        "Chou-fleur",
        "legumes",
        0.25,
        "piece",
        _compile_rx(r"chou[- ]fleur"),
    ),
    IngredientSpec(
        "poireaux",
        "Poireaux",
        "legumes",
        0.75,
        "piece",
        _compile_rx(r"poireaux?"),
    ),
    IngredientSpec(
        "courgettes",
        "Courgettes",
        "legumes",
        0.75,
        "piece",
        _compile_rx(r"courgettes?"),
    ),
    IngredientSpec(
        "aubergines",
        "Aubergines",
        "legumes",
        0.5,
        "piece",
        _compile_rx(r"aubergines?"),
    ),
    IngredientSpec(
        "poivrons",
        "Poivrons",
        "legumes",
        0.5,
        "piece",
        _compile_rx(r"poivrons?"),
    ),
    IngredientSpec(
        "endives",
        "Endives",
        "legumes",
        1.5,
        "piece",
        _compile_rx(r"endives?"),
    ),
    IngredientSpec(
        "avocat",
        "Avocats",
        "legumes",
        0.5,
        "piece",
        _compile_rx(r"avocats?"),
    ),
    IngredientSpec(
        "salade_verte",
        "Salade verte (laitue / mâche)",
        "legumes",
        0.25,
        "piece",
        _compile_rx(r"salade verte|salade|crudites|cesar"),
    ),
    IngredientSpec(
        "tomates_farcies_pieces",
        "Grosses tomates / tomates fraîches",
        "legumes",
        1.5,
        "piece",
        _compile_rx(r"tomates? farcies?|salade de tomates?|tarte fine tomates?"),
    ),
    IngredientSpec(
        "tomates_fraiches",
        "Tomates / tomates cerises",
        "legumes",
        100.0,
        "g",
        _compile_rx(r"tomates? cerises?|tomates?"),
        skip_if_keys=("tomates_farcies_pieces",),
    ),
    IngredientSpec(
        "brocoli",
        "Brocolis",
        "legumes",
        125.0,
        "g",
        _compile_rx(r"brocolis?"),
    ),
    IngredientSpec(
        "haricots_verts",
        "Haricots verts",
        "legumes",
        125.0,
        "g",
        _compile_rx(r"haricots? verts?"),
    ),
    IngredientSpec(
        "carottes",
        "Carottes",
        "legumes",
        125.0,
        "g",
        _compile_rx(r"carottes?"),
    ),
    IngredientSpec(
        "champignons",
        "Champignons",
        "legumes",
        100.0,
        "g",
        _compile_rx(r"champignons?"),
    ),
    IngredientSpec(
        "epinards",
        "Épinards (frais ou surgelés)",
        "legumes",
        125.0,
        "g",
        _compile_rx(r"epinards?"),
    ),
    IngredientSpec(
        "petits_pois",
        "Petits pois",
        "legumes",
        100.0,
        "g",
        _compile_rx(r"petits? pois"),
    ),
    IngredientSpec(
        "patate_douce",
        "Patates douces",
        "legumes",
        175.0,
        "g",
        _compile_rx(r"patates? douces?"),
    ),
    IngredientSpec(
        "betteraves",
        "Betteraves cuites",
        "legumes",
        100.0,
        "g",
        _compile_rx(r"betteraves?"),
    ),
    IngredientSpec(
        "chataignes",
        "Châtaignes / marrons",
        "legumes",
        80.0,
        "g",
        _compile_rx(r"chataignes?|marrons?"),
    ),
    IngredientSpec(
        "oignons",
        "Oignons",
        "legumes",
        0.5,
        "piece",
        _compile_rx(r"oignons?"),
    ),
    IngredientSpec(
        "ratatouille",
        "Légumes pour ratatouille (courgettes, aubergines, poivrons, tomates)",
        "legumes",
        180.0,
        "g",
        _compile_rx(r"ratatouille"),
    ),
    IngredientSpec(
        "macedoine",
        "Macédoine de légumes",
        "legumes",
        125.0,
        "g",
        _compile_rx(r"macedoine"),
    ),
    IngredientSpec(
        "julienne_legumes",
        "Julienne de légumes",
        "legumes",
        150.0,
        "g",
        _compile_rx(r"julienne de legumes"),
    ),
    IngredientSpec(
        "legumes_couscous",
        "Légumes pour couscous (courgettes, carottes, navets)",
        "legumes",
        180.0,
        "g",
        _compile_rx(r"legumes couscous|couscous"),
    ),
    IngredientSpec(
        "asperges",
        "Asperges",
        "legumes",
        125.0,
        "g",
        _compile_rx(r"asperges?"),
    ),
    IngredientSpec(
        "radis",
        "Radis",
        "legumes",
        0.25,
        "botte",
        _compile_rx(r"radis"),
    ),
]

_STARCH_RULES: list[IngredientSpec] = [
    IngredientSpec(
        "crozets",
        "Crozets",
        "feculents",
        80.0,
        "g",
        _compile_rx(r"crozets?|croziflette"),
    ),
    IngredientSpec(
        "gnocchis",
        "Gnocchis",
        "feculents",
        150.0,
        "g",
        _compile_rx(r"gnocchis?"),
    ),
    IngredientSpec(
        "orzo",
        "Pâtes orzo (langues d'oiseau)",
        "feculents",
        80.0,
        "g",
        _compile_rx(r"orzo"),
    ),
    IngredientSpec(
        "raviolis",
        "Raviolis frais",
        "feculents",
        150.0,
        "g",
        _compile_rx(r"raviolis?"),
    ),
    IngredientSpec(
        "nouilles_chinoises",
        "Nouilles chinoises / asiatiques",
        "feculents",
        75.0,
        "g",
        _compile_rx(r"nouilles?(?: chinoises?)?"),
    ),
    IngredientSpec(
        "feuilles_lasagnes",
        "Feuilles de lasagnes",
        "feculents",
        60.0,
        "g",
        _compile_rx(r"lasagnes?"),
    ),
    IngredientSpec(
        "pates",
        "Pâtes (spaghettis / coquillettes / penne)",
        "feculents",
        85.0,
        "g",
        _compile_rx(r"pates?|spaghettis?|coquillettes?|penne|tagliatelles?"),
        skip_if_keys=("crozets", "gnocchis", "orzo", "raviolis", "nouilles_chinoises", "feuilles_lasagnes"),
    ),
    IngredientSpec(
        "riz",
        "Riz",
        "feculents",
        80.0,
        "g",
        _compile_rx(r"riz|risotto"),
    ),
    IngredientSpec(
        "pommes_de_terre",
        "Pommes de terre",
        "feculents",
        200.0,
        "g",
        _compile_rx(r"pommes? de terre|pommes? sautees?|puree|parmentier|raclette|mont d'or|pot[- ]au[- ]feu"),
        skip_if_keys=("patate_douce",),
    ),
    IngredientSpec(
        "semoule",
        "Semoule de couscous",
        "feculents",
        75.0,
        "g",
        _compile_rx(r"semoule|couscous"),
    ),
    IngredientSpec(
        "ble",
        "Blé (type Ebly)",
        "feculents",
        75.0,
        "g",
        _compile_rx(r"ble"),
    ),
    IngredientSpec(
        "boulgour",
        "Boulgour",
        "feculents",
        75.0,
        "g",
        _compile_rx(r"boulgour"),
    ),
    IngredientSpec(
        "quinoa",
        "Quinoa",
        "feculents",
        70.0,
        "g",
        _compile_rx(r"quinoa"),
    ),
    IngredientSpec(
        "lentilles",
        "Lentilles",
        "feculents",
        70.0,
        "g",
        _compile_rx(r"lentilles?|dahl"),
    ),
    IngredientSpec(
        "pois_chiches",
        "Pois chiches",
        "feculents",
        75.0,
        "g",
        _compile_rx(r"pois chiches?"),
    ),
    IngredientSpec(
        "pois_casses",
        "Pois cassés",
        "feculents",
        70.0,
        "g",
        _compile_rx(r"pois casses?"),
    ),
    IngredientSpec(
        "haricots_rouges",
        "Haricots rouges",
        "feculents",
        75.0,
        "g",
        _compile_rx(r"haricots? rouges?|chili con carne"),
    ),
    IngredientSpec(
        "pate_tarte",
        "Pâte brisée ou feuilletée",
        "feculents",
        0.25,
        "pate",
        _compile_rx(r"quiche|tarte|friands?|chaussons?|chaussiflette"),
    ),
    IngredientSpec(
        "pain_mie",
        "Pain de mie",
        "feculents",
        2.0,
        "tranche",
        _compile_rx(r"croque[- ]monsieur"),
    ),
    IngredientSpec(
        "wraps_tortillas",
        "Tortillas / wraps",
        "feculents",
        2.0,
        "tortilla",
        _compile_rx(r"wraps?|fajitas?|quesadillas?"),
    ),
    IngredientSpec(
        "galettes_sarrasin",
        "Galettes de sarrasin",
        "feculents",
        2.0,
        "galette",
        _compile_rx(r"galettes?"),
    ),
    IngredientSpec(
        "sarrasin",
        "Sarrasin / kasha",
        "feculents",
        75.0,
        "g",
        _compile_rx(r"sarrasin"),
        skip_if_keys=("galettes_sarrasin",),
    ),
    IngredientSpec(
        "pains_naan",
        "Pains naan",
        "feculents",
        1.0,
        "naan",
        _compile_rx(r"naans?"),
    ),
    IngredientSpec(
        "pain_baguette",
        "Pain / baguette",
        "feculents",
        0.25,
        "baguette",
        _compile_rx(r"tartines?|pain"),
    ),
]

_CREMERIE_RULES: list[IngredientSpec] = [
    IngredientSpec(
        "oeufs_omelette",
        "Œufs",
        "cremerie",
        2.0,
        "oeuf",
        _compile_rx(r"omelettes?"),
    ),
    IngredientSpec(
        "oeufs_recette",
        "Œufs",
        "cremerie",
        1.0,
        "oeuf",
        _compile_rx(r"quiche|shakshuka|oeufs?|galettes? completes?|carbonara|cake sale|muffins?|gaufres?|pancakes?|crepes?"),
        skip_if_keys=("oeufs_omelette",),
    ),
    IngredientSpec(
        "creme_fraiche",
        "Crème fraîche / crème liquide",
        "cremerie",
        50.0,
        "ml",
        _compile_rx(r"creme|cremeuse?|cremeux|carbonara|blanquette|quiche|fondue de poireaux?|croziflette"),
    ),
    IngredientSpec(
        "lait_coco",
        "Lait de coco",
        "cremerie",
        75.0,
        "ml",
        _compile_rx(r"lait de coco"),
    ),
    IngredientSpec(
        "lait_bechamel",
        "Lait (pour béchamel / purée / gaufres)",
        "cremerie",
        100.0,
        "ml",
        _compile_rx(r"bechamel|puree|gaufres?|pancakes?|crepes?|lasagnes?"),
    ),
    IngredientSpec(
        "yaourt_grec",
        "Yaourt grec / fromage blanc",
        "cremerie",
        100.0,
        "g",
        _compile_rx(r"fromage blanc|yaourt grec"),
    ),
    IngredientSpec(
        "fromage_raclette",
        "Fromage à raclette",
        "cremerie",
        150.0,
        "g",
        _compile_rx(r"raclette"),
    ),
    IngredientSpec(
        "mont_dor",
        "Mont d'Or",
        "cremerie",
        0.25,
        "piece",
        _compile_rx(r"mont d'or"),
    ),
    IngredientSpec(
        "reblochon",
        "Reblochon",
        "cremerie",
        0.25,
        "piece",
        _compile_rx(r"reblochon|croziflette|chaussiflette"),
    ),
    IngredientSpec(
        "chevre",
        "Fromage de chèvre (bûche / frais)",
        "cremerie",
        50.0,
        "g",
        _compile_rx(r"chevre"),
    ),
    IngredientSpec(
        "feta",
        "Feta",
        "cremerie",
        50.0,
        "g",
        _compile_rx(r"feta"),
    ),
    IngredientSpec(
        "mozzarella",
        "Mozzarella",
        "cremerie",
        50.0,
        "g",
        _compile_rx(r"mozzarella|pizza"),
    ),
    IngredientSpec(
        "ricotta",
        "Ricotta",
        "cremerie",
        60.0,
        "g",
        _compile_rx(r"ricotta"),
    ),
    IngredientSpec(
        "parmesan",
        "Parmesan",
        "cremerie",
        25.0,
        "g",
        _compile_rx(r"parmesan|risotto|cesar"),
    ),
    IngredientSpec(
        "comte",
        "Comté",
        "cremerie",
        40.0,
        "g",
        _compile_rx(r"comte"),
    ),
    IngredientSpec(
        "cheddar",
        "Cheddar râpé / tranches",
        "cremerie",
        40.0,
        "g",
        _compile_rx(r"cheddar|quesadillas?"),
    ),
    IngredientSpec(
        "fromage_frais",
        "Fromage frais à tartiner (Mme Loïk / Vache qui rit)",
        "cremerie",
        40.0,
        "g",
        _compile_rx(r"fromage frais|mme loik|vache qui rit"),
    ),
    IngredientSpec(
        "fromage_rape",
        "Fromage râpé (emmental / gruyère)",
        "cremerie",
        30.0,
        "g",
        _compile_rx(r"gruyere|fromage rape|au fromage|gratin|gratinees?|quiche|croque[- ]monsieur"),
    ),
]

_EPICERIE_RULES: list[IngredientSpec] = [
    IngredientSpec(
        "sauce_tomate",
        "Sauce tomate / coulis",
        "epicerie",
        100.0,
        "g",
        _compile_rx(r"bolognaises?|sauce tomate|lasagnes?|chili con carne|rougail|shakshuka|pizza|kefta"),
    ),
    IngredientSpec(
        "pesto_rosso",
        "Pesto rosso",
        "epicerie",
        45.0,
        "g",
        _compile_rx(r"pesto rosso"),
    ),
    IngredientSpec(
        "pesto",
        "Pesto vert",
        "epicerie",
        45.0,
        "g",
        _compile_rx(r"pesto"),
        skip_if_keys=("pesto_rosso",),
    ),
    IngredientSpec(
        "olives",
        "Olives",
        "epicerie",
        25.0,
        "g",
        _compile_rx(r"olives?"),
    ),
    IngredientSpec(
        "moutarde",
        "Moutarde",
        "epicerie",
        15.0,
        "g",
        _compile_rx(r"moutarde"),
    ),
    IngredientSpec(
        "miel",
        "Miel",
        "epicerie",
        15.0,
        "g",
        _compile_rx(r"miel"),
    ),
    IngredientSpec(
        "sauce_soja",
        "Sauce soja / teriyaki",
        "epicerie",
        20.0,
        "ml",
        _compile_rx(r"teriyaki|soja|wok|riz cantonais"),
    ),
    IngredientSpec(
        "citron",
        "Citrons",
        "epicerie",
        0.25,
        "piece",
        _compile_rx(r"citron"),
    ),
    IngredientSpec(
        "noisettes",
        "Noisettes concassées",
        "epicerie",
        15.0,
        "g",
        _compile_rx(r"noisettes?"),
    ),
]

_TOMATO_SAUCE_HINTS = (
    "bolognaise",
    "sauce tomate",
    "pesto rosso",
    "rougail",
    "lasagne",
    "pizza",
    "chili",
    "coulis",
    "kefta",
    "bolognese",
)

_UNIT_LABELS: dict[str, tuple[str, str]] = {
    "piece": ("pièce", "pièces"),
    "oeuf": ("œuf", "œufs"),
    "tranche": ("tranche", "tranches"),
    "pate": ("pâte", "pâtes"),
    "baguette": ("baguette", "baguettes"),
    "botte": ("botte", "bottes"),
    "escalope": ("escalope", "escalopes"),
    "steak": ("steak", "steaks"),
    "cote": ("côte", "côtes"),
    "saucisse": ("saucisse", "saucisses"),
    "galette": ("galette", "galettes"),
    "tortilla": ("tortilla", "tortillas"),
    "naan": ("pain naan", "pains naan"),
}


def format_quantity(amount: float, unit: str) -> str:
    if unit == "g":
        if amount >= 1000:
            kg = round(amount / 1000.0, 1)
            if abs(kg - round(kg)) < 0.05:
                return f"{int(round(kg))} kg"
            return f"{kg:.1f}".replace(".", ",") + " kg"
        if amount >= 150:
            rounded = int(round(amount / 50.0) * 50)
        else:
            rounded = max(10, int(round(amount / 10.0) * 10))
        return f"{rounded} g"

    if unit == "ml":
        cl = amount / 10.0
        if cl >= 100:
            liters = round(cl / 100.0, 1)
            if abs(liters - round(liters)) < 0.05:
                return f"{int(round(liters))} L"
            return f"{liters:.1f}".replace(".", ",") + " L"
        rounded_cl = max(5, int(round(cl / 5.0) * 5))
        return f"{rounded_cl} cl"

    count = max(1, math.ceil(amount - 1e-9))
    singular, plural = _UNIT_LABELS.get(unit, (unit, f"{unit}s"))
    return f"{count} {singular if count == 1 else plural}"


def extract_dish_ingredients(dish: DishOut) -> list[tuple[str, str, str, float, str]]:
    """
    Extract (key, display_name, category, per_portion_qty, unit) for one dish.
    """
    name_norm = _normalize(dish.name or "")
    veggie_norm = _normalize(dish.main_veggie or "")

    found: dict[str, tuple[str, str, float, str]] = {}

    # 1. Meats (only from dish name first, then fallback to protein_type)
    meat_keys: list[str] = []
    for spec in _MEAT_RULES:
        if any(sk in found for sk in spec.skip_if_keys):
            continue
        if spec.pattern.search(name_norm):
            found[spec.key] = (spec.name, spec.category, spec.per_portion, spec.unit)
            meat_keys.append(spec.key)

    if not meat_keys and dish.protein_type in ("volaille", "viande_rouge", "porc", "poisson"):
        fallback_meats = {
            "volaille": ("volaille_fallback", "Volaille (poulet / dinde)", 130.0, "g"),
            "viande_rouge": ("boeuf_fallback", "Viande rouge (bœuf)", 130.0, "g"),
            "porc": ("porc_fallback", "Porc", 130.0, "g"),
            "poisson": ("poisson_fallback", "Filets de poisson", 140.0, "g"),
        }
        k, lbl, qty, u = fallback_meats[dish.protein_type]
        found[k] = (lbl, "viandes", qty, u)
        meat_keys.append(k)
    elif len(meat_keys) > 1:
        # Scale down when a dish combines multiple meats (e.g., couscous bœuf & poulet)
        factor = 1.0 / len(meat_keys)
        for mk in meat_keys:
            lbl, cat, qty, u = found[mk]
            if u == "g":
                found[mk] = (lbl, cat, qty * factor, u)

    # 2. Veggies (from name + main_veggie, avoiding tomato sauce duplication)
    combined_veg_text = f"{name_norm} {veggie_norm}".strip()
    is_tomato_sauce_dish = any(h in name_norm for h in _TOMATO_SAUCE_HINTS)
    veg_matched = False
    for spec in _VEGGIE_RULES:
        if any(sk in found for sk in spec.skip_if_keys):
            continue
        if spec.key == "tomates_fraiches" and is_tomato_sauce_dish and "cerise" not in combined_veg_text:
            continue
        if spec.pattern.search(combined_veg_text):
            found[spec.key] = (spec.name, spec.category, spec.per_portion, spec.unit)
            veg_matched = True

    if not veg_matched and veggie_norm not in ("", "aucun"):
        if "legumes varies" in veggie_norm or "legumes" in veggie_norm:
            found["legumes_varies"] = ("Légumes variés de saison", "legumes", 150.0, "g")
        else:
            found[f"veg_{veggie_norm}"] = (
                dish.main_veggie.capitalize(),
                "legumes",
                125.0,
                "g",
            )

    # 3. Starches & Bread (from name, else starch_type fallback)
    starch_matched = False
    has_pizza_name = bool(_compile_rx(r"pizza").search(name_norm)) and "omelette" not in name_norm
    if has_pizza_name:
        found["pate_pizza"] = ("Pâte à pizza", "feculents", 0.25, "pate")
        starch_matched = True

    for spec in _STARCH_RULES:
        if any(sk in found for sk in spec.skip_if_keys):
            continue
        if spec.pattern.search(name_norm):
            found[spec.key] = (spec.name, spec.category, spec.per_portion, spec.unit)
            starch_matched = True

    if not starch_matched and dish.starch_type != "aucun":
        starch_fallbacks = {
            "pates": ("pates", "Pâtes", 85.0, "g"),
            "riz": ("riz", "Riz", 80.0, "g"),
            "pommes_de_terre": ("pommes_de_terre", "Pommes de terre", 200.0, "g"),
            "legumineuses": ("legumineuses", "Légumineuses (lentilles / pois chiches)", 70.0, "g"),
            "pain_pate": ("pain_baguette", "Pain / pâte à tarte", 0.25, "baguette"),
            "semoule_cereales": ("semoule", "Semoule / céréales", 75.0, "g"),
        }
        if dish.starch_type in starch_fallbacks:
            k, lbl, qty, u = starch_fallbacks[dish.starch_type]
            found[k] = (lbl, "feculents", qty, u)

    # 4. Dairy, Eggs & Cheese
    for spec in _CREMERIE_RULES:
        if any(sk in found for sk in spec.skip_if_keys):
            continue
        if spec.pattern.search(name_norm):
            key = "oeufs" if spec.key in ("oeufs_omelette", "oeufs_recette") else spec.key
            if key in found:
                prev_lbl, prev_cat, prev_qty, prev_u = found[key]
                found[key] = (prev_lbl, prev_cat, max(prev_qty, spec.per_portion), prev_u)
            else:
                found[key] = (spec.name, spec.category, spec.per_portion, spec.unit)

    # 5. Sauces & Grocery
    for spec in _EPICERIE_RULES:
        if any(sk in found for sk in spec.skip_if_keys):
            continue
        if spec.pattern.search(name_norm):
            found[spec.key] = (spec.name, spec.category, spec.per_portion, spec.unit)

    return [(k, v[0], v[1], v[2], v[3]) for k, v in found.items()]


def build_shopping_list(
    cooked_dishes: list[tuple[DishOut, int, int]],
) -> list[ShoppingCategory]:
    """
    Aggregate shopping items for a list of (dish, total_portions, cook_multiplier).
    """
    agg: dict[str, dict] = {}

    for dish, portions, multiplier in cooked_dishes:
        if portions <= 0:
            continue
        dish_label = f"{dish.name} (×{multiplier})" if multiplier > 1 else dish.name
        for key, display_name, category, per_portion, unit in extract_dish_ingredients(dish):
            qty = per_portion * portions
            if key not in agg:
                agg[key] = {
                    "id": key,
                    "name": display_name,
                    "category": category,
                    "amount": qty,
                    "unit": unit,
                    "total_portions": portions,
                    "dishes": [dish_label],
                }
            else:
                entry = agg[key]
                if entry["unit"] == unit:
                    entry["amount"] += qty
                else:
                    # Compatible fallback if same key occurred with different units
                    entry["amount"] += qty
                entry["total_portions"] += portions
                if dish_label not in entry["dishes"]:
                    entry["dishes"].append(dish_label)

    categories_out: list[ShoppingCategory] = []
    for cat_key, cat_label in CATEGORY_ORDER:
        items_raw = [v for v in agg.values() if v["category"] == cat_key]
        if not items_raw:
            continue
        items_raw.sort(key=lambda x: _normalize(x["name"]))
        items = [
            ShoppingItem(
                id=it["id"],
                name=it["name"],
                category=cat_key,
                quantity_display=format_quantity(it["amount"], it["unit"]),
                total_portions=it["total_portions"],
                dishes=it["dishes"],
            )
            for it in items_raw
        ]
        categories_out.append(
            ShoppingCategory(key=cat_key, label=cat_label, items=items)
        )

    return categories_out
