"""The probe's yardsticks: rules that learn nothing."""
from experiments.yardsticks import every_word, lengths, rare_words, yardsticks

DATA = [(['fly', 'to', 'rome', 'on', 'monday'], [('city', 2, 3)]),
        (['fly', 'to', 'new', 'york', 'on', 'monday'], [('city', 2, 4)]),
        (['fly', 'to', 'oslo'], [('city', 2, 3)]),
        (['at', 'half', 'past', 'two'], [('time', 1, 4)])]


def test_every_word_finds_the_values_of_one_word_and_no_other():
    out = yardsticks(DATA)['rules']['every word is a variable']['all sentences']
    assert out['values that are exactly one variable'] == 2 and out['values'] == 4
    assert out['variables marked'] == sum(len(tokens) for tokens, _slots in DATA) == 18
    assert every_word(DATA[2:3]) == [[(0, 1), (1, 2), (2, 3)]]


def test_a_rare_word_is_one_that_occurs_seldom_in_all_the_sentences():
    assert rare_words(DATA, 1) == [[(2, 3)], [(2, 3), (3, 4)], [(2, 3)], [(0, 1), (1, 2), (2, 3), (3, 4)]]
    out = yardsticks(DATA)['rules']['a word that occurs at most 1 time is a variable']
    assert out['all sentences']['values that are exactly one variable'] == 2
    assert out['all sentences']['variables marked'] == 8
    assert out['second half']['values'] == 2 and out['second half']['values that are exactly one variable'] == 1


def test_how_long_the_values_are():
    by_length, by_kind = lengths(DATA)
    assert by_length == {'1': 2, '2': 1, '3': 1}
    assert by_kind == {'city': {'values': 3, 'one word long': 0.667}, 'time': {'values': 1, 'one word long': 0.0}}
