import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rettskriv.engine import Engine  # noqa: E402

NOB = Engine("nob")
NNO = Engine("nno")


def modern(text: str, nouncaps: bool = True, verse: bool = False, engine: Engine = NOB) -> str:
    engine.nouncaps = nouncaps
    engine.names = set()
    return engine.modernise(text, verse=verse).text


class Spelling(unittest.TestCase):
    def test_reader_sentence(self):
        self.assertEqual(
            modern("Hvad har vi vel at gjøre, for at faa Herren til daglig Gjæst i vort Hjem?"),
            "Hva har vi vel å gjøre, for å få Herren til daglig gjest i vårt hjem?",
        )

    def test_printed_text_round_trips_when_nothing_changes(self):
        text = "Thi Bøn er Hjertets Opløftelse."
        result = NOB.modernise(text)
        self.assertTrue(result.text.startswith("Thi "))

    def test_offsets_map_into_modern_text(self):
        result = NOB.modernise("Han gik ud af Huset.")
        self.assertEqual(result.text, "Han gikk ut av huset.")
        self.assertEqual(result.map_offset(len("Han gik ud af ")), len("Han gikk ut av "))


class NeverChangeMeaning(unittest.TestCase):
    """Old forms whose rule output would be another word."""

    def test_word_substitutions_are_not_made(self):
        for word in ("thi", "ei", "blot", "atter", "stedse"):
            self.assertEqual(modern(f"og {word} saa"), f"og {word} så", word)

    def test_fader_is_not_far(self):
        self.assertEqual(modern("han kyssede sin fader"), "han kysset sin fader")
        self.assertEqual(modern("og faderen sagde"), "og faderen sa")
        self.assertIn("Fader", modern("Gud Fader i Himmelen"))
        engine = Engine("nob")
        engine.nouncaps = True
        self.assertIn("sin fader", engine.modernise("han kyssede sin Fader og gik").text)
        self.assertIn("himmelske Fader", engine.modernise("vor himmelske Fader ved det").text)

    def test_lidt_suffered_is_lidd(self):
        self.assertEqual(modern("han har lidt for os"), "han har lidd for oss")
        self.assertEqual(modern("levet og lidt"), "levet og lidd")
        self.assertEqual(modern("lidt efter lidt"), "litt etter litt")

    def test_a_reader_decides_the_capital(self):
        engine = Engine("nob")
        def read(text, word, form):
            now = next(k.out for k in engine.modernise(text).tokens if k.text == word)
            return engine.modernise(text, decided={text.index(word): (word, now, form, "read")}).text
        self.assertIn("alle deres ", read("Han tilgav alle Eders Synder.", "Eders", "deres"))
        self.assertIn("den Annens", read("under Frederik den Andens Død", "Andens", "Annens"))
        self.assertTrue(read("Eders Synder ere tilgivne.", "Eders", "deres").startswith("Deres"))

    def test_at_is_the_infinitive_marker_before_old_infinitives(self):
        engine = Engine("nob")
        for text, marker in (("for at troe paa den Herre", "for å"), ("som lærte at skyde og løbe", "lærte å"),
                             ("det farlige arbeide at hale baaden", "arbeide å"), ("At gjentage det er unødigt", "Å "),
                             ("han troede, at penge var Alt", "trodde, at"), ("jeg ved, at trærne ere høie", "vet, at")):
            self.assertIn(marker, engine.modernise(text).text)

    def test_rule_traps(self):
        self.assertEqual(modern("han vil tage det"), "han vil ta det")
        self.assertEqual(modern("med Hovedet"), "med hodet")
        self.assertEqual(modern("i godt Veiret"), "i godt været")
        self.assertEqual(modern("de boede der"), "de bodde der")
        self.assertEqual(modern("han skal naae Toppen"), "han skal nå toppen")

    def test_svarede_is_the_verb_not_the_answer(self):
        self.assertEqual(modern("Han svarede ikke."), "Han svarte ikke.")

    def test_at_is_only_the_infinitive_marker_before_an_infinitive(self):
        self.assertEqual(modern("Jeg ved, at han kommer."), "Jeg vet, at han kommer.")
        self.assertEqual(modern("for at gjøre det"), "for å gjøre det")

    def test_kan_hende_stays(self):
        self.assertEqual(modern("det kan hende"), "det kan hende")
        self.assertEqual(modern("han gav hende Bogen"), "han ga henne boken")

    def test_capital_kunde_is_a_customer(self):
        self.assertEqual(modern("han kunde ikke"), "han kunne ikke")
        # left as printed, so the capital stays too
        self.assertEqual(modern("en god Kunde"), "en god Kunde")

    def test_noun_tag_and_verb_tag(self):
        self.assertEqual(modern("under Taget"), "under taket")
        self.assertEqual(modern("han har taget det"), "han har tatt det")

    def test_adjective_participle_stays(self):
        self.assertEqual(modern("den elskede Søn"), "den elskede sønn")
        self.assertEqual(modern("og Moderen elskede ham"), "og moren elsket ham")

    def test_pronoun_i(self):
        self.assertEqual(modern("Hvad have I gjort?"), "Hva har dere gjort?")
        self.assertEqual(modern("I Aar kom han."), "I år kom han.")


class Names(unittest.TestCase):
    def test_name_after_first_name_keeps_capital(self):
        NOB.nouncaps = False
        NOB.learn_book(["Jonas Lie skrev Bøger."])
        result = NOB.modernise("og Lie sagde").text
        self.assertEqual(result, "og Lie sa")

    def test_old_spelling_that_is_also_a_surname_names_nothing(self):
        # «Af» and «Øie» are modern surnames, but here old spellings of av and øye
        NOB.nouncaps = True
        NOB.learn_book(["Af Hjertet tiltræde", "et Øie Fred"])
        self.assertNotIn("Hjertet", NOB.names)
        self.assertNotIn("Fred", NOB.names)
        self.assertEqual(NOB.modernise("i Hjertet inn").text, "i hjertet inn")

    def test_names_in_a_list_still_protect_each_other(self):
        NOB.nouncaps = True
        NOB.learn_book(["Sem, Kam og Jafet"])
        self.assertIn("Kam", NOB.names)

    def test_old_spelled_word_next_to_a_name_is_no_name(self):
        NOB.nouncaps = True
        NOB.learn_book(["den onde Aand Europa"])
        self.assertNotIn("Aand", NOB.names)

    def test_old_spelled_noun_after_a_genitive_name_is_no_name(self):
        self.assertEqual(modern("Guds Naade og Herrens Haand og Josefs Raad"), "Guds nåde og Herrens hånd og Josefs råd")

    def test_an_adjective_used_as_a_noun_is_no_name(self):
        self.assertEqual(modern("og de Smaa og det Bedste"), "og de små og det beste")
        self.assertEqual(modern("hans Bys lavere Tage"), "hans bys lavere tak")   # a capital verb is a noun
        self.assertEqual(modern("og den Almægtige"), "og den Allmektige")

    def test_a_list_marker_opens_a_sentence(self):
        self.assertEqual(modern("10) Naar Vidnet lyver"), "10) Når vitnet lyver")
        self.assertEqual(modern("Han kom. 2) Vogte dig"), "Han kom. 2) Vokte deg")


class KeptSpellings(unittest.TestCase):
    def test_kept_modern_spelling_loses_the_noun_capital(self):
        self.assertEqual(modern("Vi troe paa Lykkens favre Miner"), "Vi tror på lykkens fagre miner")
        self.assertEqual(modern("i Byens Gader"), "i byens gater")

    def test_kept_old_or_ambiguous_spelling_keeps_its_capital(self):
        self.assertEqual(modern("for Eenhver"), "for Eenhver")          # an old spelling, kept
        self.assertEqual(modern("en flink Gut"), "en flink gutt")       # since the kept-word audit (round 6)

    def test_a_kept_word_takes_å_for_aa(self):
        self.assertEqual(modern("han kom maaske endogsaa"), "han kom måske endogså")
        NOB.learn_book(["han kom maaske"])  # the book writes it in lower case: a capital is no name
        self.assertEqual(modern("Maaske kom han"), "Måske kom han")

    def test_a_kept_name_or_homograph_keeps_aa(self):
        NOB.lowered = set()
        self.assertIn("Baard", modern("da sagde Baard til ham"))
        self.assertIn("vaaged", modern("han vaaged hele Natten"))

    def test_a_word_whose_å_form_shifted_meaning_stays_as_printed(self):
        self.assertEqual(modern("Gutten var kaad og glad"), "Gutten var kaad og glad")

    def test_a_word_split_into_syllables_stays_as_printed(self):
        self.assertIn("Drik-ker", modern("Han maa Drik-ker og for-stan-dig"))
        # joined, these are a name and a hyphenated word, no evidence of syllables
        self.assertIn("på-tå", modern("Og den anden Let-paa-Taa.").lower())
        self.assertIn("a-b-c-bok", modern("Det er en a-b-c-bog."))

    def test_a_bible_book_before_a_number_keeps_its_capital(self):
        self.assertIn("Ps. 50", modern("som der staar i Ps. 50 og 2 Makk. 3"))

    def test_vor_herre_keeps_its_capital(self):
        self.assertIn("Vår Herre", modern("da sagde Vor Herre til ham"))
        engine = Engine("nob")
        engine.nouncaps = True
        self.assertIn("Vårherres", engine.modernise("Som en liden Vorherres Gjest").text)

    def test_a_genitive_follows_its_noun(self):
        self.assertIn("språkets", modern("det norske Sprogets Lyde"))
        self.assertEqual(modern("om Sygdommens Beskaffenhed"), "om sykdommens beskaffenhet")
        self.assertEqual(modern("den Anden kom"), "den Anden kom")     # annen or the duck
        self.assertEqual(modern("om Dag og Nat"), "om dag og natt")    # Dag only as a first name stays


class LexiconRows(unittest.TestCase):
    def test_held_arbejde_and_imperative_sig(self):
        self.assertEqual(modern("O Held os"), "O hell oss")
        self.assertEqual(modern("et haardt Arbejde"), "et hardt arbeid")
        self.assertEqual(modern("vi maa arbejde"), "vi må arbeide")
        self.assertEqual(modern("han arbejdede"), "han arbeidet")
        self.assertEqual(modern("Ja, bare sig det"), "Ja, bare si det")
        self.assertEqual(modern("han satte sig ned"), "han satte seg ned")


class OldFormsThatAreAlsoWords(unittest.TestCase):
    """pas, slip, luk and tæl: the bank or an old keep row took them for modern words."""

    def test_pas(self):
        self.assertEqual(modern("og pas nøie paa, at"), "og pass nøye på, at")
        self.assertEqual(modern("Pas paa!"), "Pass på!")
        self.assertEqual(modern("Har du Pas?"), "Har du pass?")
        self.assertEqual(modern("Den kom saa pas langt"), "Den kom så pass langt")

    def test_pas_in_french_and_in_a_split_word_stays(self):
        self.assertIn("conçois pas", modern("Et je ne conçois pas, qu’on s’en puisse"))
        self.assertIn("trouvent pas", modern("et qui ne se trouvent pas dans le corps"))
        self.assertIn("n'ont pas", modern("actes diplomatiques qui n'ont pas encore vu"))
        self.assertIn("pas-se", modern("de maa pas-se paa", nouncaps=False))
        self.assertIn("pas se", modern("Si den den tid pas se de hun be dre paa", nouncaps=False))

    def test_slip(self):
        self.assertEqual(modern("Slip mig ind!"), "Slipp meg inn!")
        self.assertEqual(modern("han maatte give Slip paa Skib"), "han måtte gi slipp på skip")

    def test_luk(self):
        self.assertEqual(modern("Luk op, luk op!"), "Lukk opp, lukk opp!")
        self.assertEqual(modern("og luk din Dør"), "og lukk din dør")

    def test_luk_the_gospel_and_in_a_split_word_stays(self):
        self.assertIn("Luk. 10", modern("som der staar i Luk. 10, 25"))
        self.assertIn("(Luk 15)", modern("trænge til Omvendelse. (Luk 15)"))
        self.assertIn("dø ren luk kes", modern("dø ren luk kes", nouncaps=False))

    def test_tæl(self):
        self.assertEqual(modern("Tæl dem nu!"), "Tell dem nå!")
        self.assertEqual(modern("se til Himmelen, og tæl Stjernerne"), "se til himmelen, og tell stjernene")


class RejectedTargets(unittest.TestCase):
    """Right targets once refused because the word is rare in modern text."""

    def test_rare_words_are_respelled(self):
        self.assertEqual(modern("den christelige Tro"), "den kristelige tro")
        self.assertEqual(modern("Det kan hænde, at"), "Det kan hende, at")
        self.assertEqual(modern("soleids er det", engine=NNO), "soleis er det")
        self.assertEqual(modern("da valgte Storthinget en Konge"), "da valgte Stortinget en konge")

    def test_a_participle_before_its_noun_keeps_ede(self):
        self.assertEqual(modern("Skibe, ladede med gode Varer"), "Skip, ladet med gode varer")
        self.assertIn("ladede skip", modern("de tungt ladede Skibe"))
        self.assertIn("er skikket til", modern("de ere skikkede til at flyve"))
        self.assertIn("skikkede menn", modern("til Strid vel skikkede Mænd"))
        self.assertIn("best skikkede til", modern("de mest nyttige og bedst skikkede til at vække"))
        self.assertIn("bekranset med", modern("eller bekrandsede med Laurbær"))

    def test_haende_after_ved_or_paa_is_not_happen(self):
        self.assertIn("ved Hænde", modern("Selv tage mig ved Hænde, Og lede mig"))
        self.assertIn("på hænde", modern("rende paa hænde og hende"))
        self.assertIn("i hende", modern("med sin Øxe i Hænde"))

    def test_anseet_meaning_considering_stays_as_printed(self):
        self.assertIn(", anseet en", modern("vanskelig at lære udenad, anseet en Trediedeel deraf er indcirklet"))
        self.assertIn("en ansett mann", modern("han var en anseet Mand"))

    def test_a_participle_with_two_modern_forms_is_not_read_as_a_past_tense(self):
        # begrundede is begrunnede or begrunnet, so the respelling alone settles nothing
        self.assertNotIn("begrunnet", modern("mange Mænds i Erfaring begrundede Stemmer"))
        self.assertIn("stadfestet seg", modern("Dette stadfæstede sig i Tydskland"))

    def test_a_predicate_participle_takes_no_ede(self):
        self.assertIn("tjeldet", modern("blev Skaalens Vægge tjældede eller klædte med Tjæld"))

    def test_an_equally_modern_variant_is_not_swapped(self):
        # Bokmålsordboka lists both spellings, and the printed one is at least as common in modern print
        for word in ("hynder", "hyndet", "hynden", "storladen", "tiltagende", "hvisler"):
            with self.subTest(word=word):
                self.assertEqual(modern(f"der var {word} her", nouncaps=False), f"der var {word} her")
        self.assertEqual(modern("der laa Hynder og Fløielshynder"), "der lå hynder og fløyelshynder")

    def test_an_allowed_but_old_variant_is_modernised(self):
        self.assertEqual(modern("en ondartet Koldfeber"), "en ondartet kaldfeber")
        self.assertEqual(modern("Kolera og Koldfebre"), "Kolera og kaldfebre")
        self.assertEqual(modern("en gig", nouncaps=False), "en gigg")

    def test_curated_keeps_overturned_by_the_kept_word_audit(self):
        self.assertIn("skutt ut", modern("Baaden blev skudt ud"))
        self.assertIn("lys sås", modern("intet Lys saaes"))
        self.assertIn("lønn", modern("han fik sin Løn"))
        self.assertIn("i Løn", modern("og Hjertets tause Hymne steg i Løn."))
        self.assertIn("å le", modern("de begyndte at lee"))
        self.assertIn("Lee", modern("Generalen Lee kom"))

    def test_wave1_blind_review(self):
        self.assertIn("gut ter", modern("Ser du de ra ske gut ter"))
        self.assertIn("smuk ke", modern("man ge smuk ke san ge"))
        self.assertIn("flok ker", modern("I sto re flok ker fly er de"))
        self.assertIn("lab ber", modern("bamsen har lab ber."))
        self.assertIn("tin dre", modern("og stjer nen tin dre de."))
        self.assertIn("va ske", modern("maa jeg va ske di ne kop per"))
        self.assertIn("-ske", modern("Ør-ske, Ild-ske."))
        self.assertIn("Gud skje lov", modern("Gud ske Lov!"))
        self.assertIn("bjerg (berg)", modern("led (lei), bjerg (berg), nøgel"))
        self.assertIn("Bjerg, norsk", modern("Bjerg, norsk: berg."))
        self.assertIn("gavn (gagn)", modern("lave (lage), gavn (gagn), birk"))
        self.assertIn("Syndernes Gud", modern("Syndernes Gud: den Gud som tager imod"))
        self.assertIn("syndenes forlatelse", modern("til Syndernes Forladelse"))
        self.assertIn("på bleg", modern("lægges det paa bleg — helst paa marken"))
        self.assertIn("min Sandt", modern("jeg skal min Sandt betale ham"))
        self.assertIn("tallrikt besøkte", modern("paa talrig besøgte Skoler"))
        self.assertIn("Gak-ak, gak-ak", modern("hønen siger: „Gak-ak, gak-ak! jeg skal"))
        self.assertIn("Ak—arr", modern("Jeg lokker. «Ak—arr!» svarer hønen"))
        self.assertIn("slu ske", modern("Den lil le slu ske."))
        self.assertIn("M.ske", modern("et slu M.ske, et blyt B."))
        self.assertIn("Akk", modern("Ak, min Gud!"))
        self.assertIn("vistnok", modern("Der gives vistnok flere Maader"))
        self.assertIn("adskillige", modern("naar I falde i adskillige Fristelser"))
        self.assertIn("adspredte", modern("de væbnede Jyder adspredte han"))
        self.assertIn("f. eks.", modern("i de varme Lande f. Ex. Muskat"))
        self.assertIn("F. eks. Hvo", modern("F. Ex. Hvo frelste det israelitiske Folk"))
        self.assertTrue(modern("Ex. Rebekka. 1 Mos. B. 24.").startswith("Eks. Rebekka"))
        self.assertIn("De ler", modern("(De lee allesammen.)"))
        self.assertIn("lee på seg", modern("saa tog hun til at lee paa sig"))
        self.assertIn("i lys og løn", modern("Kjære Gud, i Lys og Løn.").lower())
        self.assertIn("lige loddrette", modern("først lige vandrette saa lige lodrette Linier"))

    def test_round7_blind_review(self):
        self.assertIn("hø-re", modern("mit ø-re kan hø-re."))
        self.assertIn("hø ne", modern("En hø ne paa sit re de."))
        self.assertIn("hø ge", modern("To hø ge jog en du e."))
        self.assertIn("Hø—i", modern("„Hø—i!“ sagde Bjørnen."))
        self.assertIn("høy", modern("de kjørte Hø i Laden"))
        self.assertIn("Bibelsprog", modern("et Bibelsprog, en Psalme"))
        self.assertIn("ræddes", modern("jeg ræddes ikke for at dø"))
        self.assertIn("betagen", modern("havde været betagen sine Lemmers Brug"))
        self.assertIn("kunstigt", modern("et kunstigt Næb"))
        self.assertIn("Tillykke", modern("Tillykke sad der en Skrædder paa Bredden"))
        self.assertIn("adspredes", modern("som Avner adspredes af Veiret"))
        self.assertIn("veiret", modern("da den veirede noget"))
        self.assertIn("bord", modern("tækket med Bræder"))
        self.assertIn("hittil", modern("har Gud sørget for os hidindtil?"))
        self.assertIn("helft", modern("kappens ene hælvt han bar"))
        self.assertIn("i øvrigt", modern("og i øvrigt maae vi"))
        self.assertIn("Pægle", modern("en Pot indeholder fire Pægle."))

    def test_round8_blind_review(self):
        cases = {"og utrættet væved Nettet": "utrættet", "hver Gravhøi, hvor jeg offred": "gravhøy",
                 "en Tiger, Vildsviin spæge": "spæge", "Langs med Kanten af Kjærene": "Kjærene",
                 "Blomster og Havefrugter": "hagefrukter", "saa almeenbekjendt": "allmennbekjent",
                 "sin egen sjæleringning": "sjeleringing", "efter dumbjelder": "dombjeller",
                 "grov mig indigjennem": "inn igjennom", "hoppe sig tørskoet frem": "tørrskodd",
                 "Guderne Mandevid": "mannevett", "uden Stenlægning": "steinlegging",
                 "deels adsplittet.": "adsplittet", "Sverige kristnedes noget senere": "kristnedes",
                 "et frisk Olieblad i sit Næb": "Olieblad", "Pot og Pægel": "Pægel",
                 "de smaa Gjedunger": "Gjedunger", "Tæthed og Flydbarhed": "Flydbarhed",
                 "men Daalken faldt": "Daalken", "ved en staldkarls forseelse": "stallkarls",
                 "ja, pigkjælken staar": "piggkjelken", "i hans Guldhøi": "gullhøy"}
        for text, want in cases.items():
            self.assertIn(want, modern(text), text)

    def test_an_elided_comparative_stays_as_printed(self):
        self.assertIn("vænar'", modern("det, som er vænar' en Brud", engine=NNO))


class SourceLines(unittest.TestCase):
    def test_titles_in_a_source_line_stay_as_printed(self):
        NOB.nouncaps = True
        NOB.names = set()
        out = NOB.modernise("(Af Børnevennen, 2det Oplag.)", attribution=True).text
        self.assertEqual(out, "(Av Børnevennen, 2det Oplag.)")


class LinesAndCompounds(unittest.TestCase):
    def test_capital_on_a_particle_marks_a_line_start(self):
        # verse run into prose: «Livets Ord / Af høie Himmerige»
        self.assertEqual(modern("Livets Ord Af høie Himmerige"), "Livets ord Av høye himmerike")

    def test_hyphen_part_follows_the_first(self):
        self.assertEqual(modern("over Hardanger-Fjeld"), "over Hardanger-Fjeld")
        self.assertEqual(modern("Den Hellig-Aand bringer"), "Den Hellig-Ånd bringer")
        self.assertEqual(modern("den Hellig Aand"), "den Hellig Ånd")
        self.assertEqual(modern("han saae Dyre Vaa"), "han så Dyre Vaa")
        self.assertEqual(modern("det var vaa"), "det var vå")


    def test_a_measure_does_not_end_the_sentence_before_a_ware(self):
        self.assertEqual(modern("for 3 Pd. Smør"), "for 3 pd. smør")
        self.assertEqual(modern("omtrent 500,000 Spd. Dette kan"), "omtrent 500,000 Spd. Dette kan")
        self.assertEqual(modern("et Krus, ɔ: Hunkjøn) er"), "et krus, ɔ: hunkjønn) er")

    def test_the_highest_is_god(self):
        self.assertEqual(modern("og den Høiestes Kraft skal"), "og den Høiestes kraft skal")


    def test_run_in_verse_keeps_line_capitals(self):
        NOB.nouncaps = True
        out = NOB.modernise("Og Satan Hjertet klemmer, Veed Loven ingen Trøst", run_in=True).text
        self.assertTrue(out.endswith("Vet loven ingen trøst"), out)


class Labels(unittest.TestCase):
    def test_plan(self):
        from rettskriv.labels import plan
        sure = lambda lang, kind: {"lang": lang, "lang_p": 0.95, "kind": kind, "kind_p": 0.95}
        self.assertEqual(plan("dansk-norsk", "nob", None), ("nob", False, False))
        self.assertEqual(plan("norsk-samisk", "nob", None), (None, False, False))
        self.assertEqual(plan("norsk-samisk", "nob", sure("norwegian", "prose")), ("nob", False, False))
        self.assertEqual(plan("dansk-norsk", "nob", sure("sami", "prose")), (None, False, False))
        self.assertEqual(plan("dansk-norsk", "nob", sure("norwegian", "drill")), (None, False, False))
        self.assertEqual(plan("dansk-norsk", "nob", sure("norwegian", "verse")), ("nob", True, False))
        self.assertEqual(plan("landsmaal", "nno", sure("nynorsk", "prose")), ("nno", False, False))
        dialect = {**sure("nynorsk", "prose"), "dialect": "dialect", "dialect_p": 0.9}
        self.assertEqual(plan("landsmaal", "nno", dialect), ("nno", False, True))
        self.assertEqual(plan("dansk-norsk", "nob", {**dialect, "lang": "norwegian"}), ("nob", False, False))

    def test_dialect_keeps_words(self):
        from rettskriv.engine import spelling_only
        self.assertTrue(spelling_only("staar", "står"))
        self.assertTrue(spelling_only("Sau", "sau"))
        self.assertTrue(spelling_only("Aakeren", "åkeren"))
        self.assertFalse(spelling_only("væl", "vel"))
        self.assertFalse(spelling_only("huldri", "huldra"))


class Nynorsk(unittest.TestCase):
    def test_garborg(self):
        self.assertEqual(
            modern("Ho vardt aldri trøytt av aa sjaa detta livet", nouncaps=False, engine=NNO)[:36],
            "Ho vart aldri trøytt av å sjå detta ",
        )

    def test_never_bokmal(self):
        out = modern("han saag paa deg", nouncaps=False, engine=NNO)
        self.assertEqual(out, "han såg på deg")


if __name__ == "__main__":
    unittest.main()
