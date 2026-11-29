"""Model merging with the grammar in a KATO node.

The method is hpcrd.merging (Stolcke and Omohundro 1994): the two steps, the judge and the search
are that module's, unchanged. What changes is where the grammar is and who finds the candidates.

What KATO does here:

    holds the grammar      Every production is one pattern: the symbol of the unit, then the symbols
                           it expands to, one symbol an event. A unit's symbol is `S` for the start
                           symbol, the word itself for a unit that stands for one word and was never
                           merged, and `VAR|n` for every other unit, a chunk or a class. A class's
                           words are patterns too: `VAR|n`, then `WORD|` and the word.
    finds the candidates   The merges worth trying first are of two units that stand in the same
                           place of two productions that are otherwise the same. Shown a production,
                           KATO's prediction lists the productions near it, and for each one `missing`
                           and `extras` hold what differs. One symbol missing against one extra, in
                           the same place, is such a pair.
    takes the edits        A merge or a chunk rewrites productions: the new pattern is learned and the
                           old one retired (it stays stored, predictions skip it, it can come back).

What the module does, because KATO has no call for it:

    the counts             How often each production is used. KATO counts how often a pattern was
                           learned; it has no call that adds to that count or sets it, and a merge
                           must add two counts together.
    the judge              The description length and the probability of the counts.
    the names              A unit must keep its symbol when what it expands to changes. A KATO
                           pattern's name is the hash of its content, so it cannot be that symbol:
                           an edit below would rename everything above it, and two units with the same
                           content would be one before the judge had been asked.
    the parse              Which units stand over which words of a sentence (hpcrd.chart).

`read_back()` rebuilds the grammar from what KATO returns for the stored patterns. With KATO_API set
the node is in a running KATO service (hpcrd.kato_api_node); otherwise it is the in-process node.
"""
from collections import Counter

from .alignment import read
from .kato_node import Node, bare
from .merging import START, Grammar, pre

VAR, WORD = 'VAR|', 'WORD|'


class KatoGrammar(Grammar):
    def __init__(self, name='grammar', **settings):
        super().__init__(**settings)
        self.node = Node(name, recall_threshold=0.5, max_predictions=10000)
        self.stored = {}            # production -> KATO's name for its pattern
        self.content = {}           # production -> the symbols it is stored as
        self.by_name = {}           # KATO's name -> production
        self.known = {}             # symbols -> KATO's name, for every content ever stored
        self.shelved = set()        # names retired on the node
        self.beside = {}            # production -> the productions one symbol away, as KATO reported them
        self.asked = 0              # predictions asked for
        self.learned = 0            # patterns learned
        self.retirements = 0        # patterns retired
        self.revived = 0            # retired patterns brought back

    # -- the grammar as symbols -------------------------------------------------------------------
    def symbol(self, name):
        if name == START:
            return 'S'
        words = self.words.get(name, {})
        if name not in self.rules and len(words) == 1 and name == pre(next(iter(words))):
            return next(iter(words))
        return f"{VAR}{self.order[name]}"

    def wanted(self):
        """What the node should hold now: {production: symbols}, and each unit's symbol."""
        symbols = {name: self.symbol(name) for name in self.names()}
        if len(set(symbols.values())) != len(symbols):
            raise ValueError("two units with one symbol: a word that reads as a unit's symbol")
        out = {}
        for lhs in self.names():
            for rhs in sorted(self.rules.get(lhs, {}), key=lambda rhs: self._key((lhs, rhs))):
                out[(lhs, rhs)] = (symbols[lhs],) + tuple(symbols[symbol] for symbol in rhs)
            if symbols[lhs].startswith(VAR) or lhs == START:
                for terminal in sorted(self.words.get(lhs, {})):
                    out[(lhs, f'"{terminal}"')] = (symbols[lhs], WORD + terminal)
        return out, symbols

    # -- the node ---------------------------------------------------------------------------------
    def _near(self, lhs, rhs, sign):
        """The index of what brings two units together is KATO's here: see `reconcile`."""

    def _shelve(self, production):
        name = self.stored.pop(production)
        del self.by_name[name], self.content[production]
        self.node.retire([name])
        self.shelved.add(name)
        self.retirements += 1
        for other in self.beside.pop(production, ()):
            self.beside[other].discard(production)

    def _store(self, production, symbols):
        name = self.known.get(symbols)
        if name is not None and name in self.shelved:
            self.node.unretire([name])
            self.shelved.discard(name)
            self.revived += 1
        else:
            name = bare(self.node.learn([[symbol] for symbol in symbols]))
            self.known[symbols] = name
            self.learned += 1
        self.stored[production], self.content[production], self.by_name[name] = name, symbols, production

    def _ask(self, production):
        """The productions one symbol away from this one, by KATO's prediction."""
        mine = self.content[production]
        events = [[symbol] for symbol in mine]
        found = self.node.predict(events)['predictions']
        self.asked += 1
        if len(found) >= self.node.max_predictions:
            raise RuntimeError("the node returned as many predictions as it may: some may be missing")
        for prediction in sorted(found, key=lambda p: bare(p['name'])):
            other = self.by_name.get(bare(prediction['name']))
            if other is None or other == production:
                continue
            reading = read(prediction, events, whole=True)
            if len(reading.pattern) != len(mine):
                continue
            apart = [i for i, relation in enumerate(reading.relation) if relation[0] != 'M']
            if len(apart) == 1 and reading.relation[apart[0]][:2] == ('S', apart[0]) \
                    and all(relation == ('M', i) for i, relation in enumerate(reading.relation) if i != apart[0]):
                self.beside.setdefault(production, set()).add(other)
                self.beside.setdefault(other, set()).add(production)

    def reconcile(self):
        """Bring the node to the grammar: retire what is no longer a production, learn what is new, ask
        KATO what stands near each new pattern, and rebuild the index of pairs from its answers."""
        wanted, symbols = self.wanted()
        for production in [p for p in self.stored if wanted.get(p) != self.content[p]]:
            self._shelve(production)
        fresh = [production for production in wanted if production not in self.stored]
        for production in fresh:
            self._store(production, wanted[production])
        for production in fresh:
            self._ask(production)
        named = {symbol: name for name, symbol in symbols.items()}
        near = Counter()
        for production, others in self.beside.items():
            mine = self.content[production]
            for other in others:
                theirs = self.content[other]
                if mine < theirs:                                     # each pair of productions once
                    place = next(i for i, (a, b) in enumerate(zip(mine, theirs)) if a != b)
                    if mine[place] in named and theirs[place] in named:   # two units, not two of a class's words
                        near[self._pair(named[mine[place]], named[theirs[place]])] += 1
        for lhs, productions in self.rules.items():
            for rhs in productions:
                if len(rhs) == 1 and rhs[0] != lhs:
                    near[self._pair(lhs, rhs[0])] += 1
        self.near = near

    # -- the steps, each followed by the node -----------------------------------------------------
    def incorporate(self, tokens, count=1):
        for token in tokens:
            if token == 'S' or token.startswith(VAR) or token.startswith(WORD):
                raise ValueError(f"a word that reads as a unit's symbol: {token!r}")
        out = super().incorporate(tokens, count)
        self.reconcile()
        return out

    def merge(self, x, y):
        out = super().merge(x, y)
        self.reconcile()
        return out

    def chunk(self, run):
        out = super().chunk(run)
        self.reconcile()
        return out

    def restore(self, other):
        super().restore(other)
        self.reconcile()

    # -- reading the grammar back from the node -----------------------------------------------------
    def read_back(self):
        """The productions as the node returns them: ({lhs: {rhs, ...}}, {lhs: {word, ...}}), units by symbol."""
        rules, words = {}, {}
        for production, name in self.stored.items():
            symbols = [event[0] for event in self.node.pattern(name)]
            if symbols[1].startswith(WORD):
                words.setdefault(symbols[0], set()).add(symbols[1][len(WORD):])
            else:
                rules.setdefault(symbols[0], set()).add(tuple(symbols[1:]))
        return rules, words

    def as_symbols(self):
        """The grammar the module holds, written the same way, for comparing with `read_back`."""
        _wanted, symbols = self.wanted()
        rules = {symbols[lhs]: {tuple(symbols[s] for s in rhs) for rhs in productions} for lhs, productions in self.rules.items()}
        words = {symbols[lhs]: set(found) for lhs, found in self.words.items() if symbols[lhs].startswith(VAR) or lhs == START}
        return rules, words


def kato_grammar_of(samples, name='grammar', **settings):
    grammar = KatoGrammar(name, **settings)
    for tokens, count in samples:
        grammar.incorporate(list(tokens), count)
    return grammar
