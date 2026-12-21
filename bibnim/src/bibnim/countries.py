"""Country lookup from affiliation strings and ISO-3166 alpha-2 codes."""

from __future__ import annotations

import re

_TABLE = """AF:Afghanistan|AL:Albania|DZ:Algeria|AD:Andorra|AO:Angola|AR:Argentina|AM:Armenia|AU:Australia|
AT:Austria|AZ:Azerbaijan|BS:Bahamas|BH:Bahrain|BD:Bangladesh|BB:Barbados|BY:Belarus|BE:Belgium|BZ:Belize|
BJ:Benin|BT:Bhutan|BO:Bolivia|BA:Bosnia and Herzegovina|BW:Botswana|BR:Brazil|BN:Brunei|BG:Bulgaria|
BF:Burkina Faso|BI:Burundi|KH:Cambodia|CM:Cameroon|CA:Canada|CV:Cape Verde|CF:Central African Republic|
TD:Chad|CL:Chile|CN:China|CO:Colombia|KM:Comoros|CG:Congo|CD:Democratic Republic of the Congo|CR:Costa Rica|
CI:Cote d'Ivoire|HR:Croatia|CU:Cuba|CY:Cyprus|CZ:Czech Republic|DK:Denmark|DJ:Djibouti|DO:Dominican Republic|
EC:Ecuador|EG:Egypt|SV:El Salvador|GQ:Equatorial Guinea|ER:Eritrea|EE:Estonia|SZ:Eswatini|ET:Ethiopia|FJ:Fiji|
FI:Finland|FR:France|GA:Gabon|GM:Gambia|GE:Georgia|DE:Germany|GH:Ghana|GR:Greece|GT:Guatemala|GN:Guinea|
GY:Guyana|HT:Haiti|HN:Honduras|HK:Hong Kong|HU:Hungary|IS:Iceland|IN:India|ID:Indonesia|IR:Iran|IQ:Iraq|
IE:Ireland|IL:Israel|IT:Italy|JM:Jamaica|JP:Japan|JO:Jordan|KZ:Kazakhstan|KE:Kenya|KW:Kuwait|KG:Kyrgyzstan|
LA:Laos|LV:Latvia|LB:Lebanon|LS:Lesotho|LR:Liberia|LY:Libya|LI:Liechtenstein|LT:Lithuania|LU:Luxembourg|
MO:Macao|MG:Madagascar|MW:Malawi|MY:Malaysia|MV:Maldives|ML:Mali|MT:Malta|MR:Mauritania|MU:Mauritius|
MX:Mexico|MD:Moldova|MC:Monaco|MN:Mongolia|ME:Montenegro|MA:Morocco|MZ:Mozambique|MM:Myanmar|NA:Namibia|
NP:Nepal|NL:Netherlands|NZ:New Zealand|NI:Nicaragua|NE:Niger|NG:Nigeria|KP:North Korea|MK:North Macedonia|
NO:Norway|OM:Oman|PK:Pakistan|PS:Palestine|PA:Panama|PG:Papua New Guinea|PY:Paraguay|PE:Peru|
PH:Philippines|PL:Poland|PT:Portugal|PR:Puerto Rico|QA:Qatar|RO:Romania|RU:Russia|RW:Rwanda|
SA:Saudi Arabia|SN:Senegal|RS:Serbia|SC:Seychelles|SL:Sierra Leone|SG:Singapore|SK:Slovakia|SI:Slovenia|
SO:Somalia|ZA:South Africa|KR:South Korea|SS:South Sudan|ES:Spain|LK:Sri Lanka|SD:Sudan|SR:Suriname|
SE:Sweden|CH:Switzerland|SY:Syria|TW:Taiwan|TJ:Tajikistan|TZ:Tanzania|TH:Thailand|TG:Togo|
TT:Trinidad and Tobago|TN:Tunisia|TR:Turkey|TM:Turkmenistan|UG:Uganda|UA:Ukraine|AE:United Arab Emirates|
GB:United Kingdom|US:United States|UY:Uruguay|UZ:Uzbekistan|VE:Venezuela|VN:Vietnam|YE:Yemen|ZM:Zambia|
ZW:Zimbabwe"""

ISO2: dict[str, str] = dict(
    item.split(":", 1) for item in _TABLE.replace("\n", "").split("|") if item
)

# Spellings seen in Scopus / Web of Science affiliations -> canonical name
_ALIASES = {
    "usa": "United States", "u.s.a.": "United States", "united states of america": "United States",
    "uk": "United Kingdom", "england": "United Kingdom", "scotland": "United Kingdom",
    "wales": "United Kingdom", "north ireland": "United Kingdom", "northern ireland": "United Kingdom",
    "peoples r china": "China", "people's republic of china": "China", "pr china": "China",
    "p.r. china": "China", "south korea": "South Korea", "korea": "South Korea",
    "republic of korea": "South Korea", "russian federation": "Russia", "turkiye": "Turkey",
    "türkiye": "Turkey", "czechia": "Czech Republic", "viet nam": "Vietnam", "iran (islamic republic of)": "Iran",
    "u arab emirates": "United Arab Emirates", "uae": "United Arab Emirates",
    "the netherlands": "Netherlands", "brasil": "Brazil", "taiwan, province of china": "Taiwan",
    "ivory coast": "Cote d'Ivoire", "côte d'ivoire": "Cote d'Ivoire", "swaziland": "Eswatini",
    "macedonia": "North Macedonia", "dem rep congo": "Democratic Republic of the Congo",
}
_NAMES = {name.lower(): name for name in ISO2.values()} | _ALIASES


def country_from_iso2(code: str) -> str:
    return ISO2.get(code.upper(), code.upper())


def country_from_affiliation(affiliation: str) -> str:
    """Guess the country of an affiliation string (normally its last comma-separated part)."""
    parts = [p.strip(" .;") for p in affiliation.split(",") if p.strip(" .;")]
    for part in reversed(parts[-2:]):
        key = part.lower()
        if key in _NAMES:
            return _NAMES[key]
        # WoS puts US state + ZIP + USA: "CA 94305 USA"
        if re.search(r"\busa\b", key):
            return "United States"
        tail = key.split()[-1] if key.split() else key
        if tail in _NAMES:
            return _NAMES[tail]
    return ""


def countries_from_affiliations(affiliations: list[str]) -> list[str]:
    """Distinct countries in order of first appearance."""
    seen: list[str] = []
    for aff in affiliations:
        c = country_from_affiliation(aff)
        if c and c not in seen:
            seen.append(c)
    return seen
