import copy

from viceverser import pos_rules


def test_tag_is_first_in_its_own_list():
    priorities = pos_rules.default_list(None)
    for tag, prio in priorities.items():
        if isinstance(tag, tuple):
            continue
        assert prio[0] == tag, f"{tag} n'est pas en tête de sa liste"


def test_no_empty_tag_in_priorities():
    priorities = pos_rules.default_list(None)
    for prio in priorities.values():
        assert "" not in prio


def test_lists_are_not_aliased():
    priorities = pos_rules.default_list(None)
    tags = [t for t in priorities if isinstance(t, str)]
    for i, tag1 in enumerate(tags):
        for tag2 in tags[i + 1 :]:
            assert priorities[tag1] is not priorities[tag2]


def test_repeated_calls_are_independent():
    p1 = pos_rules.default_list(None)
    p2 = pos_rules.default_list(None)
    assert p1 == p2
    # modifier le résultat d'un appel n'affecte aucun autre appel
    p1["verb"].append("zzz")
    assert "zzz" not in p2["verb"]
    p3 = pos_rules.default_list(None)
    assert "zzz" not in p3["verb"]
    assert p2 == p3


def test_module_constants_not_mutated():
    default_before = copy.deepcopy(pos_rules.POS_DEFAULT_PRIORITY)
    similarities_before = copy.deepcopy(pos_rules.POS_SIMILARITIES)
    pos_rules.default_list(None)
    pos_rules.default_list(None)
    assert pos_rules.POS_DEFAULT_PRIORITY == default_before
    assert pos_rules.POS_SIMILARITIES == similarities_before


def test_list_pos_priorities_does_not_mutate_arguments():
    postags = ["noun", "verb", "pron"]
    similarities = {"verb": ["aux"]}
    default_priority = ["noun", "verb"]
    postags_before = list(postags)
    similarities_before = copy.deepcopy(similarities)
    default_before = list(default_priority)

    priorities = pos_rules.list_pos_priorities(
        postags, similarities, default_priority
    )

    assert postags == postags_before
    assert similarities == similarities_before
    assert default_priority == default_before
    # la liste renvoyée est complétée avec tous les tags possibles
    assert set(priorities["verb"]) == {"verb", "aux", "noun", "pron"}
    assert priorities["verb"][0] == "verb"
    # combinaison ("adp", tag) utilisée pour les mots composés
    assert priorities[("adp", "verb")][0] == "adp"
    assert "adp" not in priorities[("adp", "verb")][1:]


def test_similarities_are_respected():
    priorities = pos_rules.default_list(None)
    # d'après POS_SIMILARITIES, "aux" est proche de "verb"
    assert priorities["verb"][1] == "aux"
    assert priorities["noun"][1] == "adj"


def test_adp_combination_exists_for_every_tag():
    priorities = pos_rules.default_list(None)
    for tag in [t for t in priorities if isinstance(t, str)]:
        assert ("adp", tag) in priorities
        assert priorities[("adp", tag)][0] == "adp"
