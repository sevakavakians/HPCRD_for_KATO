"""Model merging on the formal languages of its paper, with samples rebuilt by one rule
(experiments/formal_languages.py says what is the paper's and what is this work's)."""
import pytest

from experiments.formal_languages import EXAMPLE, LANGUAGES, outcome, rebuilt, search

BY_NAME = {name: (number, wanted) for name, number, _published, wanted in LANGUAGES}


def test_the_rule_gives_the_tables_number_of_strings_for_five_languages():
    cuts = {name: rebuilt(wanted, number)[1] for name, (number, wanted) in BY_NAME.items()}
    assert cuts == {'Parentheses': 8, 'a^2n': 5, '(ab)^n': 5, 'a^n b^n': 5, 'w c w reversed': 7,
                    'Addition strings': 24, 'Shape grammar': 12}        # the table: 23 and 11 for the last two


def test_rebuilt_counts_add_up_to_fifty_and_follow_the_probabilities():
    samples, _cut = rebuilt(BY_NAME['Parentheses'][1], 8)
    assert sorted((count for _string, count in samples), reverse=True) == [30, 10, 3, 3, 1, 1, 1, 1]
    assert dict(samples)[tuple('()')] == 30 and dict(samples)[tuple('(())')] == 10
    samples, _cut = rebuilt(BY_NAME['a^n b^n'][1], 5)
    assert [count for _string, count in samples] == [26, 13, 6, 3, 2]


def test_the_worked_example_gives_the_target_grammar_by_every_search_that_looks_ahead():
    wanted = BY_NAME['a^n b^n'][1]
    for how in (('best first', 2), ('best first', 5), ('two levels', 1), ('two levels', 2), ('beam', 3, 6)):
        grammar, _seconds = search(EXAMPLE, how)
        assert outcome(grammar, wanted, 12) == 'the target grammar', how


@pytest.mark.parametrize('name', ['Parentheses', 'a^2n', '(ab)^n', 'a^n b^n', 'w c w reversed'])
def test_beam_search_of_width_three_finds_the_target_grammar(name):
    number, wanted = BY_NAME[name]
    samples, _cut = rebuilt(wanted, number)
    grammar, _seconds = search(samples, ('beam', 3, 6))
    assert outcome(grammar, wanted, 12) == 'the target grammar'


@pytest.mark.parametrize('name', ['a^2n', '(ab)^n', 'a^n b^n', 'w c w reversed'])
def test_two_level_best_first_looking_two_ahead_finds_the_target_grammar(name):
    number, wanted = BY_NAME[name]
    samples, _cut = rebuilt(wanted, number)
    grammar, _seconds = search(samples, ('two levels', 2))
    assert outcome(grammar, wanted, 12) == 'the target grammar'


def test_best_first_leaves_the_parenthesis_strings_right_and_two_productions_too_many():
    number, wanted = BY_NAME['Parentheses']
    samples, _cut = rebuilt(wanted, number)
    grammar, _seconds = search(samples, ('two levels', 2))
    assert outcome(grammar, wanted, 12) == 'another grammar for the same strings (checked to 12 terminals)'
    assert len(grammar.rules['S']) == 5
