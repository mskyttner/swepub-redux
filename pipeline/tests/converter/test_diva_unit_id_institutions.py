from xml.sax.saxutils import escape

import pytest

from pipeline.convert import convert
from pipeline.modsstylesheet import ModsStylesheet

# Institutions with their own copy of the DiVA stylesheet (resources/modsstylesheet/<code>_stylesheet.xml). Each must
# resolve the department affiliation of a personal name to the id on the matching corporate name, like
# general_stylesheet.xml does (see test_diva_unit_id.py).
# (code, the organisation text the stylesheet matches, the part after it in the affiliation, the corporate name parts)
INSTITUTIONS = [
    ("konstfack", "Konstfack", "Grafisk design & illustration", ["Konstfack", "Institutionen för design (DIV)", "Grafisk design & illustration"]),
    ("liu", "Linköpings universitet", "Pedagogik och didaktik", ["Linköpings universitet", "Institutionen för beteendevetenskap och lärande", "Pedagogik och didaktik"]),
    ("ltu", "Luleå tekniska universitet", "Geoteknologi", ["Luleå tekniska universitet", "Institutionen för samhällsbyggnad och naturresurser", "Geoteknologi"]),
    ("ri", "RISE", "Jordbruks- och Miljöteknik", ["RISE", "SP – Sveriges Tekniska Forskningsinstitut", "Jordbruks- och Miljöteknik"]),
    ("ths", "Teologiska högskolan Stockholm", "Avdelningen för religionsvetenskap", ["Teologiska högskolan Stockholm", "Avdelningen för religionsvetenskap"]),
    ("uniarts", "Stockholms konstnärliga högskola", "Institutionen för dans", ["Stockholms konstnärliga högskola", "Institutionen för dans"]),
]


def _oai(code):
    return f"http://{code}.diva-portal.org/dice/oai"


def _record(code, affiliation, *corporate_names):
    return f"""
    <record xmlns="http://www.openarchives.org/OAI/2.0/">
      <header><identifier>oai:DiVA.org:{code}-1</identifier></header>
      <metadata>
        <mods xmlns="http://www.loc.gov/mods/v3" xmlns:xlink="http://www.w3.org/1999/xlink" version="3.2">
          <recordInfo><recordContentSource>{code}</recordContentSource></recordInfo>
          <titleInfo><title>A title</title></titleInfo>
          <name type="personal" authority="{code}">
            <namePart type="family">Doe</namePart><namePart type="given">Jane</namePart>
            <role><roleTerm type="code" authority="marcrelator">aut</roleTerm></role>
            <affiliation>{escape(affiliation)}</affiliation>
          </name>
          {"".join(corporate_names)}
        </mods>
      </metadata>
    </record>
    """


def _corporate(code, href, *name_parts):
    href_attr = f' xlink:href="{href}"' if href else ""
    parts = "".join(f"<namePart>{escape(p)}</namePart>" for p in name_parts)
    return (
        f'<name type="corporate" authority="{code}"{href_attr}>{parts}'
        '<role><roleTerm type="code" authority="marcrelator">pbl</roleTerm></role></name>'
    )


def _local_ids(code, xml):
    doc = convert(ModsStylesheet(code, _oai(code)).apply(xml))
    values = []

    def walk(affiliation):
        for identifier in affiliation.get("identifiedBy", []):
            if identifier.get("@type") == "Local" and identifier.get("source", {}).get("code") == f"{code}.se":
                values.append(identifier["value"])
        for parent in affiliation.get("isPartOf") or []:
            walk(parent)

    for contribution in doc["instanceOf"]["contribution"]:
        for affiliation in contribution.get("hasAffiliation", []):
            walk(affiliation)
    return values


@pytest.mark.parametrize("code,org,department,parts", INSTITUTIONS)
def test_institution_stylesheet_uses_the_unit_id(code, org, department, parts):
    xml = _record(code, f"{org}, {department}", _corporate(code, "874123", *parts))
    assert _local_ids(code, xml) == ["874123"]


@pytest.mark.parametrize("code,org,department,parts", INSTITUTIONS)
def test_institution_stylesheet_keeps_the_name_without_a_matching_unit(code, org, department, parts):
    xml = _record(code, f"{org}, {department}", _corporate(code, "874123", "Another organisation"))
    assert _local_ids(code, xml) == [department]


def test_gih_matches_affiliations_containing_newlines():
    # gih affiliations contain newlines and are split on "GIH, "
    affiliation = "Gymnastik- och idrottshögskolan, GIH, \n    Institutionen för rörelse, kultur och samhälle"
    corporate = _corporate("gih", "884003", "Gymnastik- och idrottshögskolan, GIH", "Institutionen för rörelse, kultur och samhälle")
    assert _local_ids("gih", _record("gih", affiliation, corporate)) == ["884003"]


def test_gih_matches_corporate_name_parts_with_extra_whitespace():
    affiliation = "Gymnastik- och idrottshögskolan, GIH, Institutionen för rörelse, kultur och samhälle"
    corporate = _corporate("gih", "884003", "Gymnastik- och idrottshögskolan, GIH", "\n   Institutionen för rörelse, kultur och samhälle\n")
    assert _local_ids("gih", _record("gih", affiliation, corporate)) == ["884003"]


def test_gih_keeps_the_name_without_a_matching_unit():
    affiliation = "Gymnastik- och idrottshögskolan, GIH, Institutionen för rörelse, kultur och samhälle"
    corporate = _corporate("gih", "884003", "Another organisation")
    assert _local_ids("gih", _record("gih", affiliation, corporate)) == ["Institutionen för rörelse, kultur och samhälle"]


# An affiliation that is only the institution matches the corporate name of one namePart and gets the institution's id
ORGS = [
    ("konstfack", "Konstfack"),
    ("liu", "Linköpings universitet"),
    ("ltu", "Luleå tekniska universitet"),
    ("ri", "RISE"),
    ("ths", "Teologiska högskolan Stockholm"),
    ("uniarts", "Stockholms konstnärliga högskola"),
    ("gih", "Gymnastik- och idrottshögskolan"),
    ("kkh", "Kungl. Konsthögskolan"),
    ("nationalmuseum", "Nationalmuseum"),
    ("naturvardsverket", "Naturvårdsverket"),
]


@pytest.mark.parametrize("code,org", ORGS)
def test_institution_level_affiliation_gets_the_institution_id(code, org):
    xml = _record(code, org, _corporate(code, "873250", org))
    assert _local_ids(code, xml) == ["873250"]


@pytest.mark.parametrize("code,org", ORGS)
def test_institution_level_affiliation_without_a_matching_unit_gets_no_local_id(code, org):
    xml = _record(code, org, _corporate(code, "873250", "Another organisation"))
    assert _local_ids(code, xml) == []
