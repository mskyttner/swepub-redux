from pipeline.convert import convert
from pipeline.modsstylesheet import ModsStylesheet

KTH_OAI = "http://kth.diva-portal.org/dice/oai"

DEPARTMENT = "Mikroelektronik och Informationsteknik, IMIT"


def _corporate(href, *name_parts, description=None):
    href_attr = f' xlink:href="{href}"' if href else ""
    desc = f"<description>{description}</description>" if description else ""
    parts = "".join(f"<namePart>{p}</namePart>" for p in name_parts)
    return (
        f'<name type="corporate" authority="kth"{href_attr}>{parts}{desc}'
        '<role><roleTerm type="code" authority="marcrelator">pbl</roleTerm></role></name>'
    )


def _record(affiliation, *corporate_names):
    return f"""
    <record xmlns="http://www.openarchives.org/OAI/2.0/">
      <header><identifier>oai:DiVA.org:kth-1</identifier></header>
      <metadata>
        <mods xmlns="http://www.loc.gov/mods/v3" xmlns:xlink="http://www.w3.org/1999/xlink" version="3.2">
          <recordInfo><recordContentSource>kth</recordContentSource></recordInfo>
          <titleInfo><title>A title</title></titleInfo>
          <name type="personal" authority="kth" xlink:href="u1abcdef">
            <namePart type="family">Doe</namePart><namePart type="given">Jane</namePart>
            <role><roleTerm type="code" authority="marcrelator">aut</roleTerm></role>
            <affiliation>{affiliation}</affiliation>
          </name>
          {"".join(corporate_names)}
        </mods>
      </metadata>
    </record>
    """


def _local_kth_ids(xml):
    """The values of the kth.se Local identifiers on the affiliations of the converted record."""
    doc = convert(ModsStylesheet("kth", KTH_OAI).apply(xml))
    values = []

    def walk(affiliation):
        for identifier in affiliation.get("identifiedBy", []):
            if identifier.get("@type") == "Local" and identifier.get("source", {}).get("code") == "kth.se":
                values.append(identifier["value"])
        for parent in affiliation.get("isPartOf") or []:
            walk(parent)

    for contribution in doc["instanceOf"]["contribution"]:
        for affiliation in contribution.get("hasAffiliation", []):
            walk(affiliation)
    return values


def test_department_affiliation_gets_the_unit_id_from_the_corporate_name():
    xml = _record(
        f"KTH, {DEPARTMENT}",
        _corporate("5995", "KTH", "Skolan för informations- och kommunikationsteknik (ICT)", DEPARTMENT),
    )
    assert _local_kth_ids(xml) == ["5995"]


def test_first_and_last_name_part_are_used_for_the_match():
    xml = _record(
        "KTH, Elektronik och inbyggda system",
        _corporate("879249", "KTH", "Skolan för elektroteknik och datavetenskap (EECS)", "Elektroteknik",
                   "Elektronik och inbyggda system"),
    )
    assert _local_kth_ids(xml) == ["879249"]


def test_same_id_on_several_corporate_names_is_not_ambiguous():
    xml = _record(
        f"KTH, {DEPARTMENT}",
        _corporate("5995", "KTH", "School A", DEPARTMENT),
        _corporate("5995", "KTH", "School B", DEPARTMENT),
    )
    assert _local_kth_ids(xml) == ["5995"]


def test_ambiguous_ids_keep_the_department_name():
    # Same first and last name part, different ids: the text cannot tell them apart
    xml = _record(
        "KTH, Elektronik och inbyggda system",
        _corporate("879249", "KTH", "EECS", "Elektroteknik", "Elektronik och inbyggda system"),
        _corporate("879300", "KTH", "EECS", "Elektroteknik", "Elektronik och inbyggda system",
                   "Elektronik och inbyggda system"),
    )
    assert _local_kth_ids(xml) == ["Elektronik och inbyggda system"]


def test_no_matching_corporate_name_keeps_the_department_name():
    xml = _record(
        f"KTH, {DEPARTMENT}",
        _corporate("5995", "KTH", "Skolan för informations- och kommunikationsteknik (ICT)", "Another department"),
    )
    assert _local_kth_ids(xml) == [DEPARTMENT]


def test_corporate_name_without_href_keeps_the_department_name():
    xml = _record(f"KTH, {DEPARTMENT}", _corporate(None, "KTH", "School", DEPARTMENT))
    assert _local_kth_ids(xml) == [DEPARTMENT]


def test_research_group_without_href_adds_no_local_id():
    # A research group is exported as a corporate name without xlink:href; its affiliation has no ", "
    xml = _record(
        "KTH MoveAbility",
        _corporate("5995", "KTH", "School", DEPARTMENT),
        _corporate(None, "KTH MoveAbility", description="Research Group"),
    )
    assert _local_kth_ids(xml) == []


def test_institution_level_affiliation_gets_the_institution_id():
    xml = _record("KTH", _corporate("177", "KTH"))
    assert _local_kth_ids(xml) == ["177"]


def test_institution_level_affiliation_without_a_matching_unit_gets_no_local_id():
    xml = _record("KTH", _corporate("5995", "KTH", DEPARTMENT))
    assert _local_kth_ids(xml) == []
