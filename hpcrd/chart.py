"""Parsing with a grammar of hpcrd.merging: the best derivation of a sample, all of its derivations,
and the likelihood of samples at the best production probabilities. No KATO here.

`Chart` finds the most probable derivation (the Viterbi parse, thesis 4.2.3) bottom up. It is what
says, for one sentence, which nonterminal stands over which words.

`derivations` lists every derivation of a short sample and `likelihood` uses them to find the
production probabilities under which the samples are most probable (expectation-maximisation).
The thesis prints that likelihood after every step of its worked example (4.3.2), so it is the
number that says whether the two steps here do what the thesis's do.
"""
import math
from collections import Counter

from .merging import START


class Chart:
    def __init__(self, grammar):
        """Production probabilities are (count + alpha) / (total + alpha0): the mean under the prior."""
        self.grammar = grammar
        self.lex = {}                  # terminal -> [(nonterminal, log probability)]
        self.first = {}                # nonterminal -> [(lhs, rhs, log probability)] with it first on the right
        nested = START in grammar.uses
        for lhs in grammar.names():
            fan, total = grammar.expansions(lhs), grammar.total[lhs]
            alpha = grammar.alpha0 / fan
            for terminal, count in sorted(grammar.words.get(lhs, {}).items()):
                self.lex.setdefault(terminal, []).append((lhs, math.log((count + alpha) / (total + grammar.alpha0))))
            for rhs, count in sorted(grammar.rules.get(lhs, {}).items(), key=lambda p: grammar._key((lhs, p[0]))):
                self.first.setdefault(rhs[0], []).append((lhs, rhs, math.log((count + alpha) / (total + grammar.alpha0))))
        self.nested = nested

    def parse(self, tokens, top=START):
        """The most probable derivation of `tokens` from `top`: (log probability, tree) or None.

        A tree is (nonterminal, first, after, children); a nonterminal over one terminal has no children.
        """
        n = len(tokens)
        best = {}                      # (nonterminal, i, j) -> (log probability, how)
        items = {}                     # (i, j) -> {(lhs, rhs, dot): (log probability, how)}
        ends = {}                      # (i, j) -> the nonterminals found over it
        for length in range(1, n + 1):
            for i in range(n - length + 1):
                j = i + length
                found, here = {}, {}
                if length == 1:
                    for lhs, logp in self.lex.get(tokens[i], ()):
                        if lhs not in found or logp > found[lhs][0]:
                            found[lhs] = (logp, None)
                for m in range(i + 1, j):
                    for (lhs, rhs, dot), (logp, how) in items.get((i, m), {}).items():
                        child = best.get((rhs[dot], m, j))
                        if child is None:
                            continue
                        score, made = logp + child[0], how + ((rhs[dot], m, j),)
                        if dot + 1 == len(rhs):
                            if lhs not in found or score > found[lhs][0]:
                                found[lhs] = (score, made)
                        elif (lhs, rhs, dot + 1) not in here or score > here[(lhs, rhs, dot + 1)][0]:
                            here[(lhs, rhs, dot + 1)] = (score, made)
                changed = sorted(found, key=self.grammar.order.get)
                while changed:         # productions of a single nonterminal, over the same words
                    again = []
                    for name in changed:
                        for lhs, rhs, logp in self.first.get(name, ()):
                            if len(rhs) != 1:
                                continue
                            score = logp + found[name][0]
                            if lhs not in found or score > found[lhs][0] + 1e-12:
                                found[lhs] = (score, ((name, i, j),))
                                again.append(lhs)
                    changed = again
                for name in sorted(found, key=self.grammar.order.get):
                    best[(name, i, j)] = found[name]
                    for lhs, rhs, logp in self.first.get(name, ()):
                        if len(rhs) < 2 or (lhs == START and i and not self.nested):
                            continue
                        score = logp + found[name][0]
                        if (lhs, rhs, 1) not in here or score > here[(lhs, rhs, 1)][0]:
                            here[(lhs, rhs, 1)] = (score, ((name, i, j),))
                if here:
                    items[(i, j)] = here
                ends[(i, j)] = found
        if (top, 0, n) not in best:
            return None

        def tree(node, seen=()):
            name, i, j = node
            how = best[node][1]
            if how is None or node in seen:
                return (name, i, j, [])
            return (name, i, j, [tree(child, seen + (node,)) for child in how])

        return best[(top, 0, n)][0], tree((top, 0, n))


def nodes(tree):
    """Every nonterminal of a tree with the words it stands over: [(nonterminal, first, after)], the top first."""
    name, i, j, children = tree
    out = [(name, i, j)]
    for child in children:
        out += nodes(child)
    return out


def used(tree, tokens):
    """The productions a tree uses: Counter of (lhs, rhs) and (lhs, '"terminal"')."""
    name, i, _j, children = tree
    out = Counter()
    if not children:
        out[(name, f'"{tokens[i]}"')] += 1
        return out
    out[(name, tuple(child[0] for child in children))] += 1
    for child in children:
        out.update(used(child, tokens))
    return out


def derivations(grammar, tokens, top=START):
    """Every derivation of a short sample, as the productions it uses: {frozenset of (production, uses): how many}.

    A derivation that comes back to the same nonterminal over the same words is left out.
    """
    tokens, memo = tuple(tokens), {}

    def spans(name, i, j, open_):
        key = (name, i, j)
        if key in open_:
            return {}
        if not open_ and key in memo:
            return memo[key]
        out = Counter()
        if j == i + 1 and tokens[i] in grammar.words.get(name, {}):
            out[frozenset({((name, f'"{tokens[i]}"'), 1)})] += 1
        for rhs in grammar.rules.get(name, {}):
            for uses, many in sequence(rhs, i, j, open_ | {key}).items():
                bag = Counter(dict(uses))
                bag[(name, rhs)] += 1
                out[frozenset(bag.items())] += many
        if not open_:
            memo[key] = out
        return out

    def sequence(rhs, i, j, open_):
        if len(rhs) == 1:
            return spans(rhs[0], i, j, open_)
        out = Counter()
        for m in range(i + 1, j - len(rhs) + 2):
            left = spans(rhs[0], i, m, open_ if m == j else frozenset())
            if not left:
                continue
            right = sequence(rhs[1:], m, j, frozenset())
            for a, many_a in left.items():
                for b, many_b in right.items():
                    bag = Counter(dict(a))
                    for production, uses in b:
                        bag[production] += uses
                    out[frozenset(bag.items())] += many_a * many_b
        return out

    return dict(spans(top, 0, len(tokens), frozenset()))


def likelihood(grammar, samples, base=10.0, rounds=2000, close=1e-13):
    """The log likelihood of the samples at the production probabilities that make them most probable.

    `samples`: [(tokens, count)]. Returns None if a sample has no derivation.
    """
    ways = []
    for tokens, count in samples:
        found = derivations(grammar, tokens)
        if not found:
            return None
        ways.append((count, [(dict(uses), many) for uses, many in sorted(found.items(), key=lambda item: sorted(map(repr, item[0])))]))
    lhs_of = {}
    for lhs, productions in grammar.rules.items():
        for rhs in productions:
            lhs_of[(lhs, rhs)] = lhs
    for lhs, words in grammar.words.items():
        for terminal in words:
            lhs_of[(lhs, f'"{terminal}"')] = lhs
    fan = Counter(lhs_of.values())
    p = {production: 1.0 / fan[lhs] for production, lhs in lhs_of.items()}
    last = None
    for _ in range(rounds):
        expected, total = Counter(), 0.0
        for count, found in ways:
            weights = [many * math.prod(p[production] ** uses for production, uses in bag.items()) for bag, many in found]
            whole = math.fsum(weights)
            if whole <= 0.0:
                return None
            total += count * math.log(whole)
            for weight, (bag, _many) in zip(weights, found):
                for production, uses in bag.items():
                    expected[production] += count * uses * weight / whole
        if last is not None and abs(total - last) < close:
            break
        last = total
        sums = Counter()
        for production, value in expected.items():
            sums[lhs_of[production]] += value
        p = {production: (expected[production] / sums[lhs] if sums[lhs] else 0.0) for production, lhs in lhs_of.items()}
    return total / math.log(base)


def strings(grammar, longest, top=START, uniform=True):
    """Every string of at most `longest` terminals the grammar derives from `top`, with its probability.

    `uniform`: every production of a nonterminal equally likely; otherwise by count. {tuple of terminals: probability}.
    A grammar in which a nonterminal can derive itself over the same words gets the strings right and
    the probabilities of the derivations that do not go round.
    """
    share = {}
    for lhs in grammar.names():
        fan, total = grammar.expansions(lhs), grammar.total[lhs]
        for rhs, count in grammar.rules.get(lhs, {}).items():
            share[(lhs, rhs)] = 1.0 / fan if uniform else count / total
        for terminal, count in grammar.words.get(lhs, {}).items():
            share[(lhs, terminal)] = 1.0 / fan if uniform else count / total
    table = {}                                    # (nonterminal, length) -> {string: probability}

    def run(rhs, length):
        """The strings of that length a run of nonterminals derives."""
        if len(rhs) == 1:
            return table.get((rhs[0], length), {})
        out = Counter()
        for first in range(1, length - len(rhs) + 2):
            left = table.get((rhs[0], first), {})
            if not left:
                continue
            for b, pb in run(rhs[1:], length - first).items():
                for a, pa in left.items():
                    out[a + b] += pa * pb
        return out

    names = grammar.names()
    for length in range(1, longest + 1):
        for name in names:
            found = Counter()
            if length == 1:
                for terminal in grammar.words.get(name, {}):
                    found[(terminal,)] += share[(name, terminal)]
            for rhs in grammar.rules.get(name, {}):
                if len(rhs) > 1:
                    for string, p in run(rhs, length).items():
                        found[string] += share[(name, rhs)] * p
            table[(name, length)] = found
        for _ in range(len(names)):                # productions of a single nonterminal, to a fixed point
            changed = False
            for name in names:
                for rhs in grammar.rules.get(name, {}):
                    if len(rhs) == 1:
                        for string, p in list(table[(rhs[0], length)].items()):
                            if string not in table[(name, length)]:
                                table[(name, length)][string] = share[(name, rhs)] * p
                                changed = True
            if not changed:
                break
    out = {}
    for length in range(1, longest + 1):
        out.update(table.get((top, length), {}))
    return out
