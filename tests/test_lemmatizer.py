import os

import pytest
import spacy

# importe le module pour enregistrer la factory spacy
import viceverser.lemmatizer  # noqa: F401
from viceverser.lemmatizer import (
    Lemmatizer,
    analyze_word_with_prefix,
    packaged_data_path,
)


@pytest.fixture(scope="module")
def nlp():
    return spacy.blank("fr")


@pytest.fixture(scope="module")
def lemmatizer(nlp):
    return Lemmatizer(nlp)


def make_doc(nlp, text, pos_tags):
    doc = nlp(text)
    assert len(doc) == len(pos_tags), (
        f"tokenisation inattendue: {text!r}"
    )
    for token, pos in zip(doc, pos_tags):
        token.pos_ = pos
    return doc


def test_packaged_data_exists():
    assert os.path.exists(packaged_data_path("fr_ud.dic"))
    assert os.path.exists(packaged_data_path("fr_ud.aff"))


def test_packaged_data(nlp):
    # le lemmatizer utilise toujours les données fournies
    # avec le package
    lem = Lemmatizer(nlp)
    doc = make_doc(nlp, "chevaux", ["NOUN"])
    assert lem.get_lemma(doc[0]) == "cheval"


def test_exception_lemmas(lemmatizer, nlp):
    doc = make_doc(nlp, "sommes sont", ["VERB", "AUX"])
    assert lemmatizer.get_lemma(doc[0]) == "être"
    assert lemmatizer.get_lemma(doc[1]) == "être"


def test_hunspell_lemmas(lemmatizer, nlp):
    doc = make_doc(nlp, "chevaux parle", ["NOUN", "VERB"])
    assert lemmatizer.get_lemma(doc[0]) == "cheval"
    assert lemmatizer.get_lemma(doc[1]) == "parler"


def test_rule_fallback_verb(lemmatizer, nlp):
    # verbe inconnu du lexique: reconstruction de l'infinitif
    doc = make_doc(nlp, "mangons", ["VERB"])
    assert lemmatizer.get_lemma(doc[0]) == "manger"


def test_rule_fallback_strips_plural(lemmatizer, nlp):
    doc = make_doc(nlp, "zyxqux", ["NOUN"])
    assert lemmatizer.get_lemma(doc[0]) == "zyxqu"


def test_rule_fallback_er_verb_unchanged(lemmatizer, nlp):
    doc = make_doc(nlp, "zyxquer", ["VERB"])
    assert lemmatizer.get_lemma(doc[0]) == "zyxquer"


def test_rule_lemmatize_empty_word(lemmatizer):
    assert lemmatizer.rule_lemmatize("", "noun") == ""
    assert lemmatizer.rule_lemmatize("", "verb") == ""


def test_peut_etre(lemmatizer, nlp):
    # "peut-être" est un adverbe invariable: son lemme est
    # lui-même, pas "pouvoir-être"
    doc = make_doc(nlp, "peut-être", ["ADV"])
    assert lemmatizer.get_lemma(doc[0]) == "peut-être"


def test_rendez_vous(lemmatizer, nlp):
    # "rendez-vous" est un nom composé invariable: son lemme est
    # lui-même, pas "rendez-vous-vous" (lemmatisation par composants)
    doc = make_doc(nlp, "rendez-vous", ["NOUN"])
    assert lemmatizer.get_lemma(doc[0]) == "rendez-vous"


def test_tou_tes(lemmatizer, nlp):
    # "tou·tes" (forme inclusive plurielle de "tout") a pour
    # lemme "tous·te", comme les autres formes du paradigme
    for pos in ("ADJ", "DET", "PRON"):
        doc = make_doc(nlp, "tou·tes", [pos])
        assert lemmatizer.get_lemma(doc[0]) == "tous·te"


def test_compound_word(lemmatizer, nlp):
    doc = nlp("artistes-peintres")
    with doc.retokenize() as retokenizer:
        retokenizer.merge(doc[0:3])
    doc[0].pos_ = "NOUN"
    assert lemmatizer.get_lemma(doc[0]) == "artiste-peintre"


def test_untagged_token_does_not_crash(lemmatizer, nlp):
    # sans morphologizer, token.pos == 0
    doc = nlp("Bonjour monde")
    assert all(t.pos == 0 for t in doc)
    for token in doc:
        lemma = lemmatizer.get_lemma(token)
        assert isinstance(lemma, str) and lemma


def test_inclusive_lemma(lemmatizer, nlp):
    # "les" est le pluriel de "le·a" (forme inclusive de "le/la"):
    # c'est le contenu du lexique, pas un bug
    doc = make_doc(nlp, "les", ["DET"])
    assert lemmatizer.get_lemma(doc[0]) == "le·a"


def test_inclusive_possessive_lemmas(lemmatizer, nlp):
    # "ma" et "ta" ont pour lemmes les formes inclusives
    # "mon·a" et "ton·a" (contenu du lexique)
    doc = make_doc(nlp, "ma ta", ["DET", "DET"])
    assert lemmatizer.get_lemma(doc[0]) == "mon·a"
    assert lemmatizer.get_lemma(doc[1]) == "ton·a"


def test_inclusive_possessive_headwords(lemmatizer, nlp):
    # les formes inclusives elles-mêmes sont des entrées du lexique:
    # leur lemme est elles-mêmes
    doc = make_doc(nlp, "mon·a ton·a", ["DET", "DET"])
    assert lemmatizer.get_lemma(doc[0]) == "mon·a"
    assert lemmatizer.get_lemma(doc[1]) == "ton·a"


def test_antisocial(lemmatizer, nlp):
    # "antisocial" doit être lemmatisé comme "antisocial·e"
    # (entrée inclusive du lexique), pas comme "anti"
    for pos in ("ADJ", "NOUN"):
        doc = make_doc(nlp, "antisocial", [pos])
        assert lemmatizer.get_lemma(doc[0]) == "antisocial·e"


def test_call_sets_lemmas(lemmatizer, nlp):
    doc = make_doc(nlp, "chevaux parle", ["NOUN", "VERB"])
    lemmatizer(doc)
    assert [t.lemma_ for t in doc] == ["cheval", "parler"]


def test_factory(nlp):
    # l'exemple du README: add_pipe sans configuration
    nlp2 = spacy.blank("fr")
    component = nlp2.add_pipe("viceverser_lemmatizer")
    assert isinstance(component, Lemmatizer)
    doc = nlp2("chevaux")
    doc[0].pos_ = "NOUN"
    component(doc)
    assert doc[0].lemma_ == "cheval"


def test_instances_have_independent_priorities(nlp):
    lem1 = Lemmatizer(nlp)
    lem2 = Lemmatizer(nlp)
    assert lem1.pos_priorities == lem2.pos_priorities
    lem1.pos_priorities["verb"].append("zzz")
    assert "zzz" not in lem2.pos_priorities["verb"]
    lem3 = Lemmatizer(nlp)
    assert "zzz" not in lem3.pos_priorities["verb"]


def test_lemmatization_is_order_independent(nlp):
    # le lemme d'un mot ne dépend pas des mots lemmatisés avant lui
    doc1 = make_doc(nlp, "mangons zyxqux", ["VERB", "NOUN"])
    doc2 = make_doc(nlp, "zyxqux mangons", ["NOUN", "VERB"])
    lem1, lem2 = Lemmatizer(nlp), Lemmatizer(nlp)
    lemmas1 = {t.text: lem1.get_lemma(t) for t in doc1}
    lemmas2 = {t.text: lem2.get_lemma(t) for t in doc2}
    assert lemmas1 == lemmas2


def test_analyze_word_with_prefix():
    # format réel renvoyé par hunspell pour "prémangerions"
    entry = (
        "pa:pré st:pré po:pfx pa:mangerions"
        " st:manger po:verb is:cnd is:1pl"
    ).encode()
    assert analyze_word_with_prefix(entry) == "prémanger".encode()
    # un seul radical: pas de mot composé
    assert analyze_word_with_prefix(b"st:seul po:noun") is None


def test_prefixed_word(lemmatizer, nlp):
    doc = make_doc(nlp, "prémangerions", ["VERB"])
    assert lemmatizer.get_lemma(doc[0]) == "prémanger"
