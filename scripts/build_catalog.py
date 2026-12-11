#!/usr/bin/env python3
"""Builds the full Motto Immortal hero catalog JSON and downloads local assets."""

from __future__ import annotations

import concurrent.futures
import html
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE_DIR = Path(r"d:\Programming\miheroes")
OUT_DIR = BASE_DIR
ASSETS_DIR = OUT_DIR / "assets"
CARDS_DIR = ASSETS_DIR / "cards"
ICONS_DIR = ASSETS_DIR / "icons"
SKILLS_DIR = ASSETS_DIR / "skills"
DATA_DIR = OUT_DIR / "data"

DB_ORIGIN = "https://motto-immortal-db.com"
R2_ORIGIN = "https://pub-e35e94828bf347ca93c3d2c6a50d06f6.r2.dev"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

RU_NAMES = {
    "abaddon": "Абаддон",
    "agni": "Агни",
    "amaterasu": "Аматэрасу",
    "amunra": "Амон-Ра",
    "ananke": "Ананке",
    "anubis": "Анубис",
    "aoqin": "Ао Цинь",
    "apollo": "Аполлон",
    "ares": "Арес",
    "artemis": "Артемида",
    "athena": "Афина",
    "atropo": "Атропос",
    "atropos": "Атропос",
    "baal": "Баал",
    "bastet": "Бастет",
    "beelzebub": "Вельзевул",
    "behemoth": "Бегемот",
    "bellona": "Беллона",
    "brahma": "Брахма",
    "brunhild": "Брунгильда",
    "cancer": "Рак",
    "canopicjar": "Канопа",
    "cerberus": "Цербер",
    "chang_e": "Чанъэ",
    "change": "Чанъэ",
    "chiyou": "Чи Ю",
    "chronos": "Хронос",
    "cronus": "Кронос",
    "cupid": "Купидон",
    "daji": "Дацзи",
    "dionysus": "Дионис",
    "durga": "Дурга",
    "echidna": "Ехидна",
    "eris": "Эрида",
    "erlang": "Эрлан",
    "fenrir": "Фенрир",
    "flora": "Флора",
    "freya": "Фрейя",
    "gabriel": "Гавриил",
    "gaiya": "Гайя",
    "gaia": "Гайя",
    "ganesha": "Ганеша",
    "guanyu": "Гуань Юй",
    "hades": "Аид",
    "hecate": "Геката",
    "heket": "Хекет",
    "heqet": "Хекет",
    "hel": "Хель",
    "helios": "Гелиос",
    "hephaestus": "Гефест",
    "hera": "Гера",
    "heracles": "Геракл",
    "hermes": "Гермес",
    "horus": "Гор",
    "houyi": "Хоу И",
    "indra": "Индра",
    "isis": "Исида",
    "izanagi": "Идзанаги",
    "izanami": "Идзанами",
    "janus": "Янус",
    "jingwei": "Цзинвэй",
    "kali": "Кали",
    "khepri": "Хепри",
    "kraken": "Кракен",
    "kratos": "Кратос",
    "kronos": "Кронос",
    "lancelot": "Ланселот",
    "leviathan": "Левиафан",
    "lilith": "Лилит",
    "loki": "Локи",
    "lucifer": "Люцифер",
    "mazu": "Мацзу",
    "medusa": "Медуза",
    "mengpo": "Мэн По",
    "meret": "Мерет",
    "michael": "Михаил",
    "minerva": "Минерва",
    "monkeyking": "Сунь Укун",
    "morrigan": "Морриган",
    "nezha": "Нэчжа",
    "nuwa": "Нюйва",
    "nyx": "Никс",
    "odin": "Один",
    "osiris": "Осирис",
    "pan": "Пан",
    "pandora": "Пандора",
    "persephone": "Персефона",
    "phoenix": "Феникс",
    "poseidon": "Посейдон",
    "prometheus": "Прометей",
    "ra": "Ра",
    "raphael": "Рафаил",
    "saturn": "Сатурн",
    "sekhmet": "Сехмет",
    "selene": "Селена",
    "set": "Сет",
    "shiva": "Шива",
    "siren": "Сирена",
    "sobek": "Себек",
    "sol": "Сол",
    "susanoo": "Сусаноо",
    "tefnut": "Тефнут",
    "thanatos": "Танатос",
    "themis": "Фемида",
    "thor": "Тор",
    "thoth": "Тот",
    "tiamat": "Тиамат",
    "tyr": "Тюр",
    "uranus": "Уран",
    "valkyrie": "Валькирия",
    "venus": "Венера",
    "vesta": "Веста",
    "vishnu": "Вишну",
    "vulcan": "Вулкан",
    "wukong": "Сунь Укун",
    "xiwangmu": "Си Ванму",
    "yama": "Яма",
    "yaoji": "Яоцзи",
    "yinglong": "Инлун",
    "ymir": "Имир",
    "zaojun": "Цзао Цзюнь",
    "zeus": "Зевс",
}

TAG_RU = {
    "playstyle_area_damage": "АоЕ урон",
    "playstyle_basic_attack_scaler": "Базовые атаки",
    "playstyle_dot": "Периодический урон",
    "playstyle_burst": "Взрывной урон",
    "playstyle_summon": "Призыв",
    "summon": "Призыв",
    "enemy_crowd_control": "Контроль врагов",
    "enemy_atk_down": "Срез атаки",
    "enemy_armor_reduction": "Срез брони",
    "enemy_energy_drain": "Сжигание энергии",
    "enemy_healing_reduction": "Антихил",
    "enemy_vulnerability": "Уязвимость",
    "team_energy_restore": "Залив энергии",
    "team_heal": "Лечение команды",
    "team_shield": "Щиты команде",
    "team_atk_up": "Бафф атаки",
    "team_dmg_reduction": "Снижение урона пати",
    "team_cleanse": "Очищение",
    "team_cc_immunity": "Антиконтроль",
    "self_heal": "Самоисцеление",
    "self_shield": "Личный щит",
    "self_dodge": "Уклонение",
    "self_hit_avoid": "Неуязвимость",
    "self_cc_resistance": "Стойкость к контролю",
    "self_atk_up": "Бафф своей атаки",
    "self_atk_speed": "Скорость атаки",
    "self_energy_restore": "Набор энергии",
    "self_dmg_reduction": "Личный резист",
}

FACTION_RU = {
    "diamonds": "Буби",
    "clubs": "Трефы",
    "hearts": "Черви",
    "spades": "Пики",
    "starglint": "Звёздный",
}

CLASS_RU = {
    "tank": "Танк",
    "warrior": "Воин",
    "archer": "Стрелок",
    "mage": "Маг",
    "support": "Саппорт",
    "assassin": "Ассасин",
}

ROLE_RU = {
    "hefty": "Стойкость",
    "arcane": "Магия",
    "nimble": "Ловкость",
}

RARITY_RU = {
    "legendary": "Легендарный",
    "epic": "Эпический",
    "common": "Обычный",
}


def strip_tags(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    # Fix spacing around punctuation introduced by inline spans
    text = re.sub(r"\s+([.,:;!?%])", r"\1", text)
    return text


def fetch_text(url: str, retries: int = 2, timeout: int = 15) -> str:
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", "ignore")
        except Exception as err:
            last_err = err
            if attempt < retries:
                time.sleep(0.5 * (attempt + 1))
    raise RuntimeError(f"Failed to fetch {url}: {last_err}")


def download_file(url: str, dest: Path, fallback_url: str | None = None) -> bool:
    if dest.exists() and dest.stat().st_size > 200:
        return True
    dest.parent.mkdir(parents=True, exist_ok=True)
    for target in [u for u in (url, fallback_url) if u]:
        for attempt in range(3):
            try:
                req = urllib.request.Request(target, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=15) as resp:
                    data = resp.read()
                if len(data) > 200 and not data.lstrip().startswith(b"<!DOCTYPE"):
                    tmp = dest.with_suffix(dest.suffix + ".tmp")
                    tmp.write_bytes(data)
                    os.replace(tmp, dest)
                    return True
            except Exception:
                time.sleep(0.4 * (attempt + 1))
    return False


def parse_catalog_html(catalog_html: str) -> list[dict]:
    pattern = re.compile(
        r'<div class="hero-wrapper\s+rarity-([^"\s]+)"([^>]*)>.*?<a class="hero-card" href="/heroes/([^"/?#]+)"[^>]*>(.*?)</a>\s*</div>',
        re.S,
    )
    heroes: list[dict] = []
    seen: set[str] = set()
    for match in pattern.finditer(catalog_html):
        rarity_cls, attrs_str, slug, inner_card = match.groups()
        slug = slug.strip().lower()
        if not slug or slug in seen:
            continue
        seen.add(slug)

        def get_attr(name: str) -> str:
            m = re.search(rf'data-{name}="([^"]*)"', attrs_str)
            return html.unescape(m.group(1)).strip() if m else ""

        alt_m = re.search(r'alt="([^"]*?)\s+portrait"', inner_card, re.I)
        name_en = html.unescape(alt_m.group(1)).strip() if alt_m else slug.replace("-", " ").title()
        if not name_en:
            name_en = slug.replace("-", " ").title()

        tags_raw = get_attr("tags")
        tags = [t.strip() for t in tags_raw.split("|") if t.strip()] if tags_raw else []
        faction = get_attr("faction").lower() or "diamonds"
        cls_name = get_attr("class").lower() or "warrior"
        role = get_attr("role").lower() or "hefty"
        rarity = get_attr("rarity").lower() or rarity_cls.lower() or "common"

        name_ru = RU_NAMES.get(slug) or RU_NAMES.get(re.sub(r"[^a-z]", "", slug), name_en)

        heroes.append(
            {
                "slug": slug,
                "nameEn": name_en,
                "nameRu": name_ru,
                "faction": faction,
                "factionRu": FACTION_RU.get(faction, faction),
                "class": cls_name,
                "classRu": CLASS_RU.get(cls_name, cls_name),
                "role": role,
                "roleRu": ROLE_RU.get(role, role),
                "rarity": rarity,
                "rarityRu": RARITY_RU.get(rarity, rarity),
                "tags": tags,
                "tagsRu": [TAG_RU.get(t, t.replace("_", " ")) for t in tags],
            }
        )
    return heroes


def parse_hero_detail(slug: str) -> tuple[dict, list[tuple[str, Path]]]:
    url = f"{DB_ORIGIN}/ru/heroes/{slug}/"
    page = fetch_text(url, retries=2, timeout=15)

    # Overall tier
    overall_m = re.search(r'class="lt-overall-label">[^<]*</span><span class="lt-grade"[^>]*>([^<]+)</span>', page)
    overall_tier = overall_m.group(1).strip() if overall_m else ""

    def parse_tier_group(label: str) -> dict[str, str]:
        m = re.search(rf'aria-label="{label}".*?</section>', page, re.S)
        res = {"early": "", "mid": "", "end": ""}
        if not m:
            return res
        tiles = re.findall(r'lt-grade-tile-label">([^<]+)</span><span class="lt-grade-tile-value"[^>]*>([^<]+)</span>', m.group(0))
        for k, v in tiles:
            kl = k.strip().lower()
            if "early" in kl:
                res["early"] = v.strip()
            elif "mid" in kl:
                res["mid"] = v.strip()
            elif "end" in kl:
                res["end"] = v.strip()
        return res

    pve = parse_tier_group("PvE")
    pvp = parse_tier_group("PvP")

    # Stats
    stats: dict[str, dict[str, str]] = {}
    for label, rank_num, rank_tot, val in re.findall(
        r'<span class="lt-stat-label">([^<]+)</span><span class="lt-rank">([^<]*)<em>([^<]*)</em></span><span class="lt-stat-value">([^<]+)</span>',
        page,
    ):
        key = label.strip().lower().replace(" ", "_")
        stats[key] = {
            "label": label.strip(),
            "value": val.strip(),
            "rank": f"{rank_num.strip()}{rank_tot.strip()}",
        }

    # Investment
    invest = {"minRelic": "", "recRelic": "", "throne": ""}
    inv_m = re.search(r'id="sec-invest".*?</section>', page, re.S)
    if inv_m:
        for lbl, val in re.findall(r'lt-sublabel">([^<]+)</p><p class="lt-invest-value">([^<]+)</p>', inv_m.group(0)):
            ll = lbl.strip().lower()
            if "minimum" in ll:
                invest["minRelic"] = val.strip()
            elif "recommendation" in ll:
                invest["recRelic"] = val.strip()
            elif "throne" in ll:
                invest["throne"] = val.strip()

    # Skills
    skills: list[dict] = []
    skill_downloads: list[tuple[str, Path]] = []
    panels = re.findall(r'<article class="lt-skill-panel[^"]*" data-skill="([^"]+)">(.*?)</article>', page, re.S)
    for slot, body in panels:
        name_m = re.search(r'<h3 class="lt-skill-name">(.*?)</h3>', body, re.S)
        skill_name = strip_tags(name_m.group(1)) if name_m else slot

        tags = [strip_tags(t) for t in re.findall(r'<span class="lt-tag[^"]*">(.*?)</span>', body, re.S)]
        icon_m = re.search(r'<img class="lt-skill-icon-lg" src="([^"]+)"', body)
        icon_url = icon_m.group(1).strip() if icon_m else ""
        icon_local = ""
        if icon_url:
            fname = icon_url.split("/")[-1].split("?")[0]
            if fname:
                icon_local = f"assets/skills/{fname}"
                skill_downloads.append((icon_url, SKILLS_DIR / fname))

        text_m = re.search(r'<p class="lt-skill-text">(.*?)</p>', body, re.S)
        desc = strip_tags(text_m.group(1)) if text_m else ""

        upgrades = []
        for lvl, utext in re.findall(
            r'<span class="lt-upgrade-lvl">(.*?)</span><span class="lt-upgrade-text">(.*?)</span>',
            body,
            re.S,
        ):
            upgrades.append({"level": strip_tags(lvl), "text": strip_tags(utext)})

        skills.append(
            {
                "slot": slot,
                "name": skill_name,
                "tags": tags,
                "icon": icon_local,
                "description": desc,
                "upgrades": upgrades,
            }
        )

    return {
        "tier": overall_tier,
        "ratings": {"overall": overall_tier, "pve": pve, "pvp": pvp},
        "stats": stats,
        "investment": invest,
        "skills": skills,
    }, skill_downloads


def fetch_release_dates() -> dict[str, dict]:
    try:
        b = fetch_text(f"{DB_ORIGIN}/banners/")
        m = re.search(r'<script[^>]*>(\[\{"id":.*?\])</script>', b, re.S)
        if not m:
            return {}
        arr = json.loads(m.group(1))
    except Exception:
        return {}

    slug_alias = {"jiutian-xuannv": "xuannv"}
    releases: dict[str, dict] = {}
    for item in arr:
        if item.get("kind") == "new" and item.get("heroSiteId"):
            slug = slug_alias.get(item["heroSiteId"].lower(), item["heroSiteId"].lower())
            start = (item.get("start") or "").strip()
            if not start or start.upper() == "TBA":
                start = ""
            order = item.get("order") or 0
            if slug == "xuannv" and order == 0:
                order = 16
            if slug not in releases or (order and (not releases[slug]["releaseOrder"] or order < releases[slug]["releaseOrder"])):
                releases[slug] = {"releaseDate": start, "releaseOrder": order}
    return releases


def seed_featured_guides(heroes: list[dict]) -> None:
    """Populate full Russian guide text for Mazu and Yaoji so Admin edits start pre-filled."""
    for h in heroes:
        h["gameCardArt"] = f"assets/cards/{h['slug']}.webp"
        if h["slug"] == "mazu":
            h["hasGuide"] = True
            h["guideUrl"] = "mazu/"
            h["cardArt"] = "mazu/assets/mazu-art.jpg"
            h["tierBadge"] = "PvE A · Релик +20"
            h["teaser"] = "Управление таймингом входящего урона: масс-щит 500% от АТК, отложенный урон и +200% энергии со старта."
            h["roleSummary"] = (
                "Мацзу — саппорт, чья ключевая механика — управление таймингом входящего урона. "
                "Ульта укрывает весь отряд щитом и растягивает часть удара во времени, Скил 3 вытаскивает "
                "просевших союзников, а Скил 1 и Релик ускоряют старт боя энергией и баффом атаки."
            )
            h["skillTexts"] = {
                "skill1": "При вступлении в бой все союзные юниты один раз применяют лунные печати. Если при этом применяются Священные печати, они получают 100 ед. энергии и бонус к атаке в размере 60%.",
                "skill2": "За каждого выжившего союзника Мацзу получает на 20% меньше урона, а её восстановление энергии со временем увеличивается на 10%.",
                "skill3": "Мацзу лечит самого ослабленного союзника на объём здоровья, равный 250% от атаки плюс 25% от потерянного здоровья. На максимальном уровне скила этот эффект распространяется на 1-го дополнительного союзника.",
                "ult": "Мацзу даёт всем союзникам щит в размере 500% от атаки. В течение следующих 8 секунд 40% получаемого ими урона откладывается и наносится постепенно в течение 5 сек.",
                "relic": "При применении Ульты повышает атаку всех союзников на 30% на 8 секунд, а также 50% получаемого ими урона откладывается и наносится постепенно в течение 7 секунд.\n\nКроме того, при входе в бой Мацзу получает 200% энергии.",
            }
            h["verdictLead"] = "Мацзу не спасает от взрывного урона. Она делает так, что у команды появляется время этот урон пережить."
            h["verdictBody"] = (
                "Её геймплей — это управление таймингом входящего урона. Ульта закрывает щитом весь отряд и растягивает часть удара во времени, чтобы он не приходил весь сразу. Скил 3 вытаскивает союзников с низкого здоровья, а Скил 1 даёт энергию на старте боя и прибавку к атаке. Реликвия усиливает ту же идею: временный бафф атаки команде и более частое использование Ульты.\n\n"
                "Работает ли Мацзу, зависит от команды. Щиты и лечение перекрывают отложенный урон. Энергия ускоряет следующие применения Ульты. Керри использует бафф атаки, чтобы не отпускать врага.\n\n"
                "Поэтому брать её стоит тогда, когда команда наносит много урона, но часто погибает. Если же команда и так не умирает, Мацзу почти ничего не даст — её сила в защите, а не в уроне, и нехватку урона она не решит."
            )
            h["pros"] = [
                "Смягчает пиковый урон: щит 500% от АТК всей пати и растягивание 40–50% урона на 5–7 секунд.",
                "Мощный стартовый разгон: +200% энергии с Релика +20 и бафф +60% атаки / +100 энергии со Священных печатей.",
                "Уверенно держит просевшие цели (+250% АТК и 25% потерянного HP) и сама получает меньше урона, пока союзники живы.",
            ]
            h["cons"] = [
                "Не закрывает нехватку собственного ДПС команды — её ценность раскрывается только при сильном керри.",
                "В отрядах, где выживаемость уже стабильна и без дополнительной защиты, слот Мацзу становится избыточным.",
                "Для раскрытия стартовой Ульты и полного потенциала требует прокачки Релика как минимум до +20.",
            ]
        elif h["slug"] == "yaoji":
            h["hasGuide"] = True
            h["guideUrl"] = "yaoji/"
            h["cardArt"] = "yaoji/assets/yaoji-art.jpg"
            h["tierBadge"] = "PvE S · PvP S · Релик +30"
            h["teaser"] = "Вселяется в передового союзника, режет атаку и хил (-60%), стакает до +50% урона и накладывает Порчу."
            h["roleSummary"] = (
                "Яоцзи — саппорт усиления урона и контроля поля боя через вселение. Со старта битвы она вселяется в самого переднего союзника, "
                "становится недоступной для атак и разворачивает вокруг него Миазматическое поле. Срезает атаку и лечение врагов, "
                "настакивает «Цветение и Порчу» до +50% входящего урона и обрушивает «Порчу» с Релика на 10 стаках, попутно прикрывая носителя."
            )
            h["skillTexts"] = {
                "skill1": "Пассивно: в начале боя Яоцзи вселяется в самого переднего союзника на 12 сек. и становится недоступной для выбора целью, создавая вокруг носителя Миазматическое поле радиусом 4 м. После выхода из носителя получает на 50% меньше урона в течение 5 сек. Активно: наносит всем врагам в поле урон, равный 210% от атаки, и накладывает 1 стак «Цветения и Порчи» (перезарядка сокращается на 30%).",
                "skill2": "Пассивно: снижает силу атаки врагов внутри Миазматического поля на 25%, а получаемые ими эффекты лечения — на 60%. Аура работает непрерывно, пока противники остаются в зоне поля вокруг носителя (или по всей арене во время действия Ульты).",
                "skill3": "Носитель получает на 40% меньше урона в течение 6 секунд и восстанавливает по 5% от максимального здоровья в секунду (до 30% макс. HP суммарно). Навык можно применить только пока Яоцзи находится внутри носителя.",
                "ult": "Расширяет Миазматическое поле на всё поле боя на 10 секунд. При активации сразу накладывает 1 стак «Цветения и Порчи» на всех врагов и добавляет ещё по 1 стаку каждые 2 сек. Каждый стак (до 10 стаков, длится 30с) увеличивает получаемый целью урон на 5% и наносит 40% от АТК Яоцзи в секунду. Если на момент каста носителя нет — мгновенно вселяется в самого переднего союзника.",
                "relic": "Когда «Цветение и Порча» на каждом враге впервые достигает 10 стаков, на цель на 5 секунд накладывается «Порча»: враг теряет 5% максимального здоровья в секунду, а его сила атаки и скорость атаки снижаются на 50%.\n\nКаждый раз, когда носитель теряет 30% от своего максимального запаса здоровья, Яоцзи немедленно применяет дополнительный каст Скила 1 по всем врагам в Миазматическом поле — ускоряя набор 10 стаков именно тогда, когда по передовой бьют сильнее всего.",
            }
            h["verdictLead"] = "Яоцзи превращает затяжной бой в мощнейший усилитель урона для всей команды, оставаясь при этом неуязвимой внутри передового союзника."
            h["verdictBody"] = (
                "Весь её геймплей строится вокруг отметки в 10 стаков «Цветения и Порчи». Одна лишь Ульта за полные 10 секунд даёт максимум 6 стаков (1 на касте + по 1 каждые 2 секунды), поэтому остальные 4 стака обязательно добираются через активные касты Скила 1 и срабатывания Релика от потери HP носителя.\n\n"
                "Критически важно помнить про позиционирование: Яоцзи всегда вселяется в самого переднего союзника, а не в главного керри. Если передовой танк/брузер упадёт до набора стаков, исчезнет и поле, и «Укрытие облачной вуали», и проки Релика.\n\n"
                "Яоцзи — саппорт под серьёзные вложения и длинные бои: в коротких стычках она не успевает раскрыть 10 стаков, зато в мидгейме и эндгейме PvE/PvP раскрывается на тир S. Ориентир по сборке — минимум Mythic + Релик 30, а в идеале Divine V."
            )
            h["pros"] = [
                "До +50% входящего урона по врагам и 400% АТК/сек на 10 стаках «Цветения и Порчи».",
                "Сильнейший контроль темпа: -25% атаки и -60% лечения врагам, а с «Порчей» ещё -50% АТК, -50% скорости атаки и -5% HP/сек.",
                "Недосягаема для фокуса врагов во время вселения (12с) и плотно сейвит передового носителя (-40% урона и +5% HP/с).",
            ]
            h["cons"] = [
                "Сама Ульта даёт лишь 5–6 стаков — без Скила 1 и Релика +30 (и проков от потери HP носителя) до 10 стаков добраться сложно.",
                "Жёстко привязана к самому переднему союзнику: ранняя смерть фронта выключает поле, защиту и доп. касты Релика.",
                "Требует высоких вложений (минимум Mythic + Релик 30) и проседает в слишком быстрых боях, где всё решается до разгона стаков.",
            ]
        else:
            h["hasGuide"] = False
            h["guideUrl"] = f"hero.html?id={h['slug']}"
            h["cardArt"] = f"assets/cards/{h['slug']}.webp"
            tier_lbl = f"Тир {h.get('tier')}" if h.get("tier") else h["rarityRu"]
            h["tierBadge"] = tier_lbl
            first_skill = h.get("skills", [{}])[0].get("name") if h.get("skills") else ""
            if first_skill:
                h["teaser"] = f"{h['factionRu']} • {h['classRu']} ({h['roleRu']}). Ульта: «{first_skill}»."
            else:
                h["teaser"] = f"{h['factionRu']} • {h['classRu']} ({h['roleRu']}). Карточка-превью из базы Motto Immortal DB."


def main() -> None:
    for d in (ASSETS_DIR, CARDS_DIR, ICONS_DIR / "factions", ICONS_DIR / "classes", ICONS_DIR / "roles", SKILLS_DIR, DATA_DIR):
        d.mkdir(parents=True, exist_ok=True)

    print("1. Fetching hero catalog from /heroes/ ...")
    catalog_html = fetch_text(f"{DB_ORIGIN}/heroes/")
    heroes = parse_catalog_html(catalog_html)
    print(f"   Parsed {len(heroes)} heroes.")

    print("2. Fetching /ru/heroes/<slug>/ details in parallel ...")
    all_skill_downloads: dict[str, Path] = {}
    failed_details: list[str] = []

    def load_detail(hero: dict) -> None:
        slug = hero["slug"]
        try:
            detail, skill_files = parse_hero_detail(slug)
            hero.update(detail)
            for u, p in skill_files:
                all_skill_downloads[u] = p
        except Exception as err:
            failed_details.append(f"{slug}: {err}")
            hero.update({"tier": "", "ratings": {}, "stats": {}, "investment": {}, "skills": []})

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(load_detail, heroes))

    if failed_details:
        print(f"   Warning: {len(failed_details)} hero details failed:", failed_details[:5])
    else:
        print("   All hero details fetched successfully.")

    print("3. Downloading icons, card portraits, and skill icons ...")
    tasks: list[tuple[str, Path, str | None]] = []

    for faction in FACTION_RU:
        tasks.append((f"{R2_ORIGIN}/icons/factions/{faction}.webp", ICONS_DIR / "factions" / f"{faction}.webp", None))
    for cls_name in CLASS_RU:
        tasks.append((f"{R2_ORIGIN}/icons/classes/{cls_name}.webp", ICONS_DIR / "classes" / f"{cls_name}.webp", None))
    for role in ROLE_RU:
        tasks.append((f"{R2_ORIGIN}/icons/roles/{role}.webp", ICONS_DIR / "roles" / f"{role}.webp", None))

    for hero in heroes:
        slug = hero["slug"]
        primary = f"{R2_ORIGIN}/heroes/cards/{slug}-360.webp?v=2026-10-28-cutouts"
        fallback = f"{R2_ORIGIN}/heroes/{slug}.webp"
        tasks.append((primary, CARDS_DIR / f"{slug}.webp", fallback))

    for url, dest in all_skill_downloads.items():
        tasks.append((url, dest, None))

    failed_assets: list[str] = []

    def run_dl(item: tuple[str, Path, str | None]) -> None:
        u, p, fb = item
        if not download_file(u, p, fb):
            failed_assets.append(f"{p.name} ({u})")

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(run_dl, tasks))

    print(f"   Downloaded {len(tasks) - len(failed_assets)}/{len(tasks)} assets.")
    if failed_assets:
        print("   Failed assets:", failed_assets[:10])

    print("4. Fetching banner release dates & seeding featured guides ...")
    releases = fetch_release_dates()
    for hero in heroes:
        info = releases.get(hero["slug"], {})
        hero["releaseDate"] = info.get("releaseDate", "")
        hero["releaseOrder"] = info.get("releaseOrder", 0)
    seed_featured_guides(heroes)

    out_json = DATA_DIR / "heroes.json"
    out_json.write_text(json.dumps(heroes, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"   Wrote {out_json} ({out_json.stat().st_size} bytes, {len(heroes)} heroes).")


if __name__ == "__main__":
    main()
