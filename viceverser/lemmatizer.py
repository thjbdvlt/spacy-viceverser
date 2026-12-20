from importlib.resources import files as resource_files
from typing import Callable, Optional, Union

import hunspell
import informifier
import spacy.lookups
from spacy.parts_of_speech import NAMES as POS_NAMES
from spacy.tokens import Doc, Token

from . import fr_exc, pos_rules


def packaged_data_path(filename: str) -> str:
    """Chemin d'un fichier de données fourni avec le package."""
    return str(resource_files("viceverser") / "data" / filename)


def analyze_word_with_prefix(analysis: bytes):
    """Analyze a compound word like "reparler", with prefix.
    [b'pa:a st:a po:pfx pa:ambiances ( st:ambiance po:noun is:pl | st:ambiancer po:verb is:ipre is:spre is:2sg )']
    This function does nothing complicated and only manage simple cases, like "prémangerions" or "XVVII".
    When a `|` symbol is encountered, the function ends.
    """
    parts = analysis.split()
    st = []
    for i in parts:
        if i == b"|":
            break
        elif i.startswith(b"st:"):
            st.append(i[3:])
    if len(st) > 1:
        return b"".join(st)
    else:
        return None


class Lemmatizer:
    def __init__(
        self,
        nlp,
        dic: Optional[Union[str, Callable]] = None,
        aff: Optional[Union[str, Callable]] = None,
        exc=fr_exc.exc,
        pfx: str = "adp",
    ):
        if dic is None:
            dic = packaged_data_path("fr_ud.dic")
        if aff is None:
            aff = packaged_data_path("fr_ud.aff")
        if callable(dic):
            dic = dic()
        if callable(aff):
            aff = aff()
        self.upos_lower = {i: POS_NAMES[i].lower() for i in POS_NAMES}
        self.lookups = spacy.lookups.Lookups()
        self.hobj = hunspell.HunSpell(dic, aff)
        self.nlp = nlp
        self.pos_priorities = pos_rules.default_list(nlp)
        self.strings = nlp.vocab.strings
        self.pfx = pfx
        for i in self.pos_priorities.keys():
            self.lookups.add_table(i, {})
        for pos in exc.keys():
            t = self.lookups.get_table(pos)
            for word, lemma in exc[pos].items():
                t.set(self.strings[word], lemma)

    def find_lemma(self, word, norm, upos) -> str:
        """Find the lemma of a word."""

        # get the table associated to the word's pos
        table = self.lookups.get_table(upos)

        # if the norm already is the table, returns the corresponding value
        if norm in table:
            return table[norm]

        # try to get word's lemma using hunspell
        lemma = self.search_lemma_hunspell(word=word, upos=upos)
        if lemma:
            table[norm] = lemma
            return lemma

        # fallback using rule lemmatization if hunspell failed
        lemma = self.rule_lemmatize(word=word, upos=upos)
        table[norm] = lemma
        return lemma

    def find_lemma_compound(
        self, word: str, norm: int, upos: str
    ) -> str:
        """Find the lemma of a hyphen-based compound word."""

        # get the table (according to word's pos)
        table = self.lookups.get_table(upos)
        strings = self.strings

        # if the word already is in the table, returns corresponding value
        if norm in table:
            return table[norm]

        # split the compound word into subwords
        subwords = [s for s in word.split("-") if s != ""]

        # end function if empty
        if len(subwords) == 0:
            table[norm] = word
            return word

        # find lemma for each subword
        subwords = [
            self.find_lemma(
                word=s,
                norm=strings[s],
                upos=(self.pfx, upos),
            )
            for s in subwords
        ]

        # join sub-lemmas
        lemma = "-".join(subwords)
        compoundnorm = strings[lemma]

        # check if lemma is in the table and add it if it's not
        if compoundnorm in table:
            known_lemma = table[compoundnorm]
            table[norm] = known_lemma
            return known_lemma

        table.set(norm, lemma)
        table.set(compoundnorm, lemma)
        return lemma

    def search_lemma_hunspell(self, word, upos):
        """Search for a lemma using Hunspell."""
        ho = self.hobj

        # end function if unknown word
        if not ho.spell(word):
            return None

        # analyze with hunspell
        analysis = ho.analyze(word)
        d = {}

        for lex_entry in analysis:
            # TODO: if "pa:" in analysis, special stuff. because things like "prévoir", that is a real verb but could also be a compound (pré-voir) are NOT ANALYZED as compound, there is no "pa:", thus there is no risk to generate errors.
            if b"pa:" in lex_entry:
                stem = analyze_word_with_prefix(lex_entry)
                if stem:
                    return stem.decode()
            attrs = lex_entry.split()
            po_tags = set()
            stem = None
            # FIXME: this functions only keeps one word for compound words like "antisocial", which MUST NOT be lemmatized as "anti", as it is now.
            for a in attrs:
                if a.startswith(b"po:"):
                    po_tags.add(a[3:])
                elif a.startswith(b"st:"):
                    if not stem:
                        stem = a[3:]
            if stem:
                for tag in po_tags:
                    d[tag.decode()] = stem

        if not d:
            return None

        for tag in self.pos_priorities[upos]:
            if tag in d:
                return d[tag].decode()

        return None

    def get_lemma(self, token: Token) -> str:
        """Assigne un lemme à un token."""
        word = token.norm_
        norm = token.norm
        upos = self.upos_lower.get(token.pos, "")
        if upos not in self.pos_priorities:
            # token sans part-of-speech (pos == 0) ou tag inconnu:
            # on utilise la liste de priorité par défaut ("x").
            upos = "x"
        if "-" in word:
            return self.find_lemma_compound(word, norm, upos)
        else:
            return self.find_lemma(word, norm, upos)

    def rule_lemmatize(self, word: str, upos: str) -> str:
        """Lemmatize a word using rules, according to pos."""
        if not word:
            return word
        if upos in ("verb", "aux") and not word.endswith("er"):
            # informifier peut échouer sur des formes inconnues
            try:
                lemma, _ = informifier.informifier(word)
            except Exception:  # noqa: BLE001
                lemma = word
        elif upos in ("noun", "adj") and word[-1] in ("x", "s"):
            lemma = word[:-1]
        else:
            lemma = word
        return lemma

    def __call__(self, doc: Doc) -> Doc:
        """Lemmatize a Doc."""
        for token in doc:
            token.lemma_ = self.get_lemma(token)
        return doc


@spacy.Language.factory(
    "viceverser_lemmatizer",
    default_config={
        "name": "viceverser_lemmatizer",
        "dic": None,
        "aff": None,
    },
)
def create_viceverser_lemmatizer(
    nlp,
    name,
    dic: Optional[Union[str, Callable]] = None,
    aff: Optional[Union[str, Callable]] = None,
) -> Lemmatizer:
    return Lemmatizer(nlp, dic, aff)
