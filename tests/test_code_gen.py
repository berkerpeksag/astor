# coding: utf-8
"""
Part of the astor library for Python AST manipulation

License: 3-clause BSD

Copyright (c) 2014 Berker Peksag
Copyright (c) 2015 Patrick Maupin
"""

import ast
import math
import sys
import textwrap
import unittest

import astor


def canonical(srctxt):
    return textwrap.dedent(srctxt).strip()

def astorexpr(x):
    return eval(astor.to_source(ast.Expression(body=x)))

def astornum(x):
    return astorexpr(ast.Constant(value=x))

class Comparisons(object):

    to_source = staticmethod(astor.to_source)

    def assertAstEqual(self, ast1, ast2):
        dmp1 = astor.dump_tree(ast1)
        dmp2 = astor.dump_tree(ast2)
        self.assertEqual(dmp1, dmp2)

    def assertAstEqualsSource(self, tree, source):
        self.assertEqual(self.to_source(tree).rstrip(), source)

    def assertAstRoundtrips(self, srctxt):
        """This asserts that the reconstituted source
           code can be compiled into the exact same AST
           as the original source code.
        """
        srctxt = canonical(srctxt)
        srcast = ast.parse(srctxt)
        dsttxt = self.to_source(srcast)
        dstast = ast.parse(dsttxt)
        self.assertAstEqual(srcast, dstast)

    def assertAstRoundtripsGtVer(self, source, min_should_work,
                                 max_should_error=None):
        if max_should_error is None:
            max_should_error = min_should_work[0], min_should_work[1] - 1
        if sys.version_info >= min_should_work:
            self.assertAstRoundtrips(source)
        elif sys.version_info <= max_should_error:
            self.assertRaises(SyntaxError, ast.parse, source)

    def assertSrcRoundtrips(self, srctxt, *, dump=False):
        """This asserts that the reconstituted source
           code is identical to the original source code.
           This is a much stronger statement than assertAstRoundtrips,
           which may not always be appropriate.
        """
        srctxt = canonical(srctxt)
        tree = ast.parse(srctxt, type_comments=True)
        gentxt = self.to_source(tree).rstrip()
        if dump:
            print(file=sys.stderr)
            print("Generated code:", file=sys.stderr)
            print(self.to_source(tree), file=sys.stderr)
            print(file=sys.stderr)
        self.assertEqual(srctxt, gentxt)

    def assertSrcDoesNotRoundtrip(self, srctxt):
        srctxt = canonical(srctxt)
        self.assertNotEqual(self.to_source(ast.parse(srctxt)).rstrip(),
                            srctxt)

    def assertSrcRoundtripsGtVer(self, source, min_should_work,
                                 max_should_error=None):
        if max_should_error is None:
            max_should_error = min_should_work[0], min_should_work[1] - 1
        if sys.version_info >= min_should_work:
            self.assertSrcRoundtrips(source)
        elif sys.version_info <= max_should_error:
            self.assertRaises(SyntaxError, ast.parse, source)


class CodegenTestCase(unittest.TestCase, Comparisons):

    maxDiff = None

    def test_imports(self):
        source = "import ast"
        self.assertSrcRoundtrips(source)
        source = "import operator as op"
        self.assertSrcRoundtrips(source)
        source = "from math import floor"
        self.assertSrcRoundtrips(source)
        source = "from .. import foobar"
        self.assertSrcRoundtrips(source)
        source = "from ..aaa import foo, bar as bar2"
        self.assertSrcRoundtrips(source)

    def test_empty_iterable_literals(self):
        self.assertSrcRoundtrips('()')
        self.assertSrcRoundtrips('[]')
        self.assertSrcRoundtrips('{}')
        # Python has no literal for empty sets, but code_gen should produce an
        # expression that evaluates to one.
        self.assertEqual(astorexpr(ast.Set([])), set())

    def test_dictionary_literals(self):
        source = "{'a': 1, 'b': 2}"
        self.assertSrcRoundtrips(source)
        another_source = "{'nested': ['structures', {'are': 'important'}]}"
        self.assertSrcRoundtrips(another_source)

    def test_try_expect(self):
        source = """
            try:
                'spam'[10]
            except IndexError:
                pass"""
        self.assertAstRoundtrips(source)

        source = """
            try:
                'spam'[10]
            except IndexError as exc:
                sys.stdout.write(exc)"""
        self.assertAstRoundtrips(source)

        source = """
            try:
                'spam'[10]
            except IndexError as exc:
                sys.stdout.write(exc)
            else:
                pass
            finally:
                pass"""
        self.assertAstRoundtrips(source)
        source = """
            try:
                size = len(iterable)
            except (TypeError, AttributeError):
                pass
            else:
                if n >= size:
                    return sorted(iterable, key=key, reverse=True)[:n]"""
        self.assertAstRoundtrips(source)

    @unittest.skipUnless(sys.version_info >= (3, 11, 0),
                            "except* introduced in Python 3.11")
    def test_try_star(self):
        source = """
            try:
                pass
            except* Exception:
                pass"""
        self.assertAstRoundtrips(source)
        source = """
            try:
                pass
            except* ImportError:
                pass
            except* ValueError as e:
                pass
            else:
                pass
            finally:
                pass"""
        self.assertAstRoundtrips(source)

    def test_del_statement(self):
        source = "del l[0]"
        self.assertSrcRoundtrips(source)
        source = "del obj.x"
        self.assertSrcRoundtrips(source)

    def test_arguments(self):
        source = """
            j = [1, 2, 3]


            def test(a1, a2, b1=j, b2='123', b3={}, b4=[]):
                pass"""
        self.assertSrcRoundtrips(source)

    def test_positional_only_arguments(self):
        source = """
        def test(a, b, /, c, *, d, **kwargs):
            pass


        def test(a=3, b=4, /, c=7):
            pass


        def test(a, b=4, /, c=8, d=9):
            pass
        """
        self.assertSrcRoundtrips(source)

    def test_pass_arguments_node(self):
        source = canonical("""
            j = [1, 2, 3]


            def test(a1, a2, b1=j, b2='123', b3={}, b4=[]):
                pass""")
        root_node = ast.parse(source)
        arguments_node = [n for n in ast.walk(root_node)
                          if isinstance(n, ast.arguments)][0]
        self.assertEqual(self.to_source(arguments_node).rstrip(),
                         "a1, a2, b1=j, b2='123', b3={}, b4=[]")
        source = """
            def call(*popenargs, timeout=None, **kwargs):
                pass"""
        # Probably also works on < 3.4, but doesn't work on 2.7...
        self.assertSrcRoundtripsGtVer(source, (3, 4), (2, 7))

    def test_attribute(self):
        self.assertSrcRoundtrips("x.foo")
        self.assertSrcRoundtrips("(5).foo")

    def test_matrix_multiplication(self):
        for source in ("(a @ b)", "a @= b"):
            self.assertAstRoundtripsGtVer(source, (3, 5))

    def test_multiple_call_unpackings(self):
        source = """
            my_function(*[1], *[2], **{'three': 3}, **{'four': 'four'})"""
        self.assertSrcRoundtripsGtVer(source, (3, 5))

    def test_right_hand_side_dictionary_unpacking(self):
        source = """
            our_dict = {'a': 1, **{'b': 2, 'c': 3}}"""
        self.assertSrcRoundtripsGtVer(source, (3, 5))

    def test_dictionary_unpacking_parens(self):
        self.assertSrcRoundtripsGtVer("f(**x)", (3, 5))
        self.assertSrcRoundtripsGtVer("{**x}", (3, 5))
        self.assertSrcRoundtripsGtVer("f(**([] or 5))", (3, 5))
        self.assertSrcRoundtripsGtVer("{**([] or 5)}", (3, 5))

    def test_async_def_with_for(self):
        source = """
            async def read_data(db):
                async with connect(db) as db_cxn:
                    data = await db_cxn.fetch('SELECT foo FROM bar;')
                async for datum in data:
                    if quux(datum):
                        return datum"""
        self.assertSrcRoundtripsGtVer(source, (3, 5))

    def test_double_await(self):
        source = """
            async def foo():
                return await (await bar())"""
        self.assertSrcRoundtripsGtVer(source, (3, 5))

    def test_class_definition_with_starbases_and_kwargs(self):
        source = """
            class TreeFactory(*[FactoryMixin, TreeBase], **{'metaclass': Foo}):
                pass"""
        self.assertSrcRoundtripsGtVer(source, (3, 0))

    def test_yield(self):
        source = "yield"
        self.assertAstRoundtrips(source)
        source = """
        def dummy():
            yield"""
        self.assertAstRoundtrips(source)
        source = "foo((yield bar))"
        self.assertAstRoundtrips(source)
        source = "(yield bar)()"
        self.assertAstRoundtrips(source)
        source = "return (yield 1)"
        self.assertAstRoundtrips(source)
        source = "return (yield from sam())"
        self.assertAstRoundtripsGtVer(source, (3, 3))
        source = "((yield a) for b in c)"
        self.assertAstRoundtrips(source)
        source = "[(yield)]"
        self.assertAstRoundtrips(source)
        source = "if (yield): pass"
        self.assertAstRoundtrips(source)
        source = "if (yield from foo): pass"
        self.assertAstRoundtripsGtVer(source, (3, 3))
        source = "(yield from (a, b))"
        self.assertAstRoundtripsGtVer(source, (3, 3))
        source = "yield from sam()"
        self.assertSrcRoundtripsGtVer(source, (3, 3))

    def test_with(self):
        source = """
            with foo:
                pass
        """
        self.assertSrcRoundtrips(source)
        source = """
            with foo as bar:
                pass
        """
        self.assertSrcRoundtrips(source)
        source = """
            with foo as bar, mary, william as bill:
                pass
        """
        self.assertAstRoundtripsGtVer(source, (2, 7))

    def test_huge_int(self):
        for n in (10**1000,
                  0xdfa21cd2a530ccc8c870aa60d9feb3b35deeab81c3215a96557abbd683d21f4600f38e475d87100da9a4404220eeb3bb5584e5a2b5b48ffda58530ea19104a32577d7459d91e76aa711b241050f4cc6d5327ccee254f371bcad3be56d46eb5919b73f20dbdb1177b700f00891c5bf4ed128bb90ed541b778288285bcfa28432ab5cbcb8321b6e24760e998e0daa519f093a631e44276d7dd252ce0c08c75e2ab28a7349ead779f97d0f20a6d413bf3623cd216dc35375f6366690bcc41e3b2d5465840ec7ee0dc7e3f1c101d674a0c7dbccbc3942788b111396add2f8153b46a0e4b50d66e57ee92958f1c860dd97cc0e40e32febff915343ed53573142bdf4b):
            self.assertEqual(astornum(n), n)

    def test_complex(self):
        source = """
            (3) + (4j) + (1+2j) + (1+0j)
        """
        self.assertAstRoundtrips(source)

        self.assertIsInstance(astornum(1+0j), complex)

    def test_inf(self):
        source = """
            (1e1000) + (-1e1000) + (1e1000j) + (-1e1000j)
        """
        self.assertAstRoundtrips(source)
        # We special case infinities in code_gen. So we will
        # return the same AST construction but it won't
        # roundtrip to 'source'. See the SourceGenerator.visit_Num
        # method for details. (#82)
        source = 'a = 1e400'
        self.assertAstRoundtrips(source)
        # Returns 'a = 1e1000'.
        self.assertSrcDoesNotRoundtrip(source)

        self.assertIsInstance(astornum((1e1000+1e1000)+0j), complex)

    def test_nan(self):
        self.assertTrue(math.isnan(astornum(float('nan'))))

        v = astornum(complex(-1e1000, float('nan')))
        self.assertEqual(v.real, -1e1000)
        self.assertTrue(math.isnan(v.imag))

        v = astornum(complex(float('nan'), -1e1000))
        self.assertTrue(math.isnan(v.real))
        self.assertEqual(v.imag, -1e1000)

    def test_unary(self):
        source = """
            -(1) + ~(2) + +(3)
        """
        self.assertAstRoundtrips(source)

    def test_pow(self):
        source = """
            (-2) ** (-3)
        """
        self.assertAstRoundtrips(source)
        source = """
            (+2) ** (+3)
        """
        self.assertAstRoundtrips(source)
        source = """
            2 ** 3 ** 4
        """
        self.assertAstRoundtrips(source)
        source = """
            -2 ** -3
        """
        self.assertAstRoundtrips(source)
        source = """
            -2 ** -3 ** -4
        """
        self.assertAstRoundtrips(source)
        source = """
            -((-1) ** other._sign)
            (-1) ** self._sign
        """
        self.assertAstRoundtrips(source)

    def test_comprehension(self):
        source = """
            ((x,y) for x,y in zip(a,b) if a)
        """
        self.assertAstRoundtrips(source)
        source = """
            fields = [(a, _format(b)) for (a, b) in iter_fields(node) if a]
        """
        self.assertAstRoundtrips(source)
        source = """
            ra = np.fromiter(((i * 3, i * 2) for i in range(10)),
                                n, dtype='i8,f8')
        """
        self.assertAstRoundtrips(source)

    def test_async_comprehension(self):
        source = """
            async def f():
                [(await x) async for x in y]
                [(await i) for i in b if await c]
                (await x async for x in y)
                {i for i in b async for i in a if await i for b in i}
        """
        self.assertSrcRoundtripsGtVer(source, (3, 6))

    def test_tuple_corner_cases(self):
        source = """
            a = ()
        """
        self.assertAstRoundtrips(source)
        source = """
            assert (a, b), (c, d)
        """
        self.assertAstRoundtrips(source)
        source = """
            return UUID(fields=(time_low, time_mid, time_hi_version,
                  clock_seq_hi_variant, clock_seq_low, node), version=1)
        """
        self.assertAstRoundtrips(source)
        source = """
            raise(os.error, ('multiple errors:', errors))
        """
        self.assertAstRoundtrips(source)
        source = """
            exec(expr, global_dict, local_dict)
        """
        self.assertAstRoundtrips(source)
        source = """
            with (a, b) as (c, d):
                pass
        """
        self.assertAstRoundtrips(source)
        self.assertAstRoundtrips(source)
        source = """
            with (a, b) as (c, d), (e,f) as (h,g):
                pass
        """
        self.assertAstRoundtripsGtVer(source, (2, 7))
        source = """
            Pxx[..., (0,-1)] = xft[..., (0,-1)]**2
        """
        self.assertAstRoundtripsGtVer(source, (2, 7))
        source = """
            responses = {
                v: (v.phrase, v.description)
                for v in HTTPStatus.__members__.values()
            }
        """
        self.assertAstRoundtripsGtVer(source, (2, 7))

    def test_output_formatting(self):
        source = """
            __all__ = ['ArgumentParser', 'ArgumentError', 'ArgumentTypeError',
                'FileType', 'HelpFormatter', 'ArgumentDefaultsHelpFormatter',
                'RawDescriptionHelpFormatter', 'RawTextHelpFormatter', 'Namespace',
                'Action', 'ONE_OR_MORE', 'OPTIONAL', 'PARSER', 'REMAINDER', 'SUPPRESS',
                'ZERO_OR_MORE']
        """  # NOQA
        self.assertSrcRoundtrips(source)

    def test_elif(self):
        source = """
            if a:
                b
            elif c:
                d
            elif e:
                f
            else:
                g
        """
        self.assertSrcRoundtrips(source)

    def test_fstrings(self):
        source = """
        x = f'{x}'
        x = f'{x.y}'
        x = f'{int(x)}'
        x = f'a{b:c}d'
        x = f'a{b!s:c{d}e}f'
        x = f'{x + y}'
        x = f'""'
        """
        self.assertSrcRoundtripsGtVer(source, (3, 6))
        source = """
        a_really_long_line_will_probably_break_things = (
            f'a{b!s:c{d}e}fghijka{b!s:c{d}e}a{b!s:c{d}e}a{b!s:c{d}e}')
        """
        self.assertSrcRoundtripsGtVer(source, (3, 6))
        source = """
        return f"functools.{qualname}({', '.join(args)})"
        """
        self.assertSrcRoundtripsGtVer(source, (3, 6))

    def test_foo(self):
        source = r'''
def _mdiff():
    r"""Test

    '\0+' --
    '\0-' --
    '\0^' --
    '\1'  --
    """
        '''
        # Raw docstrings can't exact-roundtrip (AST doesn't preserve r prefix),
        # but the AST structure should be equivalent.
        self.assertAstRoundtripsGtVer(source, (3, 6))

    def test_assignment_expr(self):
        cases = (
            "(x := 3)",
            "1 + (x := y)",
            "x = (y := 0)",
            "1 + (p := 1 if 2 else 3)",
            "[y := f(x), y**2, y**3]",
            "(2 ** 3 * 4 + 5 and 6, x := 2 ** 3 * 4 + 5 and 6)",
            "foo(x := 3, cat='vector')",
            "foo(x=(y := f(x)))",
            "any(len(longline := line) >= 100 for line in lines)",
            "[[y := f(x), x/y] for x in range(5)]",
            "lambda: (x := 1)",
            "def foo(answer=(p := 42)): pass",
            "def foo(answer: (p := 42) = 5): pass",
            "if reductor := dispatch_table.get(cls): pass",
            "while line := fp.readline(): pass",
            "while (command := input('> ')) != 'quit': pass")
        for case in cases:
            self.assertAstRoundtripsGtVer(case, (3, 8))

    def test_constant_nodes(self):
        self.assertAstEqualsSource(
            ast.Assign(targets=[ast.Name(id='spam')], value=ast.Constant(value=3)),
            "spam = 3")

        self.assertAstEqualsSource(
            ast.Assign(targets=[ast.Name(id='spam')], value=ast.Constant(value=-93)),
            "spam = -93")

        self.assertAstEqualsSource(
            ast.Assign(targets=[ast.Name(id='spam')], value=ast.Constant(value=837.3888)),
            "spam = 837.3888")

        self.assertAstEqualsSource(
            ast.Assign(targets=[ast.Name(id='spam')], value=ast.Constant(value=-0.9877)),
            "spam = -0.9877")

        self.assertAstEqualsSource(
            ast.Assign(targets=[ast.Name(id='spam')], value=ast.Constant(value=True)),
            "spam = True")

        self.assertAstEqualsSource(
            ast.Assign(targets=[ast.Name(id='spam')], value=ast.Constant(value=False)),
            "spam = False")

        self.assertAstEqualsSource(
            ast.Assign(targets=[ast.Name(id='spam')], value=ast.Constant(value=None)),
            "spam = None")

        self.assertAstEqualsSource(ast.Constant(value=Ellipsis), "...")

        self.assertAstEqualsSource(
            ast.Assign(targets=[ast.Name(id='spam')], value=ast.Constant(b"Bytes")),
            "spam = b'Bytes'")

        self.assertAstEqualsSource(
            ast.Assign(targets=[ast.Name(id='spam')], value=ast.Constant(value="String")),
            "spam = 'String'")

    def test_annassign(self):
        source = """
            a: int
            (a): int
            a.b: int
            (a.b): int
            b: Tuple[int, str, ...]
            c.d[e].f: Any
            q: 3 = (1, 2, 3)
            t: Tuple[int, ...] = (1, 2, 3)
            some_list: List[int] = []
            (a): int = 0
            a:int = 0
            (a.b): int = 0
            a.b: int = 0
        """
        self.assertAstRoundtripsGtVer(source, (3, 6))

    def test_long_annotated_assignment(self):
        source = "result: MetadataForBuildWheelResult | MetadataForBuildEditableResult | None = hook(self.meta_folder, config)\n"
        self.assertAstRoundtrips(source)

    def test_function_typing(self):
        source = canonical("""
        def foo(x : int) ->str:
            i : str = '3'
            return i
        """)
        target = canonical("""
        def foo(x: int) -> str:
            i: str = '3'
            return i
        """)
        self.assertAstEqualsSource(ast.parse(source), target)
        self.assertAstRoundtripsGtVer(source, (3, 6))

    def test_compile_types(self):
        code = '(a + b + c) * (d + e + f)\n'
        for mode in 'exec eval single'.split():
            srcast = compile(code, 'dummy', mode, ast.PyCF_ONLY_AST)
            dsttxt = self.to_source(srcast)
            if code.strip() != dsttxt.strip():
                self.assertEqual('(%s)' % code.strip(), dsttxt.strip())

    @unittest.skipUnless(sys.version_info >= (3, 10, 0),
                         "match statement introduced in Python 3.10")
    def test_match_sequence(self):
        source = canonical("""
            match command.split():
                case ['quit']:
                    ...
                # sequence pattern
                case [1 | 2]:
                    ...
                # group pattern
                case (1 | 2):
                    ...
        """)
        target = canonical("""
            match command.split():
                case ['quit']:
                    ...
                case [1 | 2]:
                    ...
                case 1 | 2:
                    ...
        """)
        self.assertAstEqualsSource(ast.parse(source), target)

    @unittest.skipUnless(sys.version_info >= (3, 10, 0),
                         "match statement introduced in Python 3.10")
    def test_match_sequence_brackets(self):
        # There is no way to tell if brackets or parentheses were used
        # from the AST. Syntactically they are identical.
        source = canonical("""
            match point:
                case (Point(x1, y1), Point(x2, y2) as p2):
                    ...
                case [Point(x1, y1), Point(x2, y2) as p2]:
                    ...

        """)
        target = canonical("""
            match point:
                case [Point(x1, y1), Point(x2, y2) as p2]:
                    ...
                case [Point(x1, y1), Point(x2, y2) as p2]:
                    ...
        """)
        self.assertAstEqualsSource(ast.parse(source), target)

    @unittest.skipUnless(sys.version_info >= (3, 10, 0),
                         "match statement introduced in Python 3.10")
    def test_match_singleton(self):
        source = canonical("""
            match x:
                case 1:
                    print('Goodbye!')
                    quit_game()
        """)
        target = canonical("""
            match x:
                case 1:
                    print('Goodbye!')
                    quit_game()
        """)
        self.assertAstEqualsSource(ast.parse(source), target)


    @unittest.skipUnless(sys.version_info >= (3, 10, 0),
                         "match statement introduced in Python 3.10")
    def test_match_star(self):
        source = canonical("""
            match x:
                case [1, 2, *rest]:
                    print('Goodbye!')
                    quit_game()
                case [*_]:
                    return 'seq'
        """)
        target = canonical("""
            match x:
                case [1, 2, *rest]:
                    print('Goodbye!')
                    quit_game()
                case [*_]:
                    return 'seq'
        """)
        self.assertAstEqualsSource(ast.parse(source), target)


    @unittest.skipUnless(sys.version_info >= (3, 10, 0),
                         "match statement introduced in Python 3.10")
    def test_match_mapping(self):
        source = canonical("""
            match x:
                case {'text': message, 'color': c, **rest}:
                    pass
                case {1: _, 2: _}:
                    print('You won!')
                    win_game()
                case {**rest}:
                    print('You Lose!')
                    lose_game()
        """)
        target = canonical("""
            match x:
                case {'text': message, 'color': c, **rest}:
                    pass
                case {1: _, 2: _}:
                    print('You won!')
                    win_game()
                case {**rest}:
                    print('You Lose!')
                    lose_game()
        """)
        self.assertAstEqualsSource(ast.parse(source), target)

    @unittest.skipUnless(sys.version_info >= (3, 10, 0),
                         "match statement introduced in Python 3.10")
    def test_match_class(self):
        source = canonical("""
            match point:
                case Point(x=0, y=0):
                    print('Origin')
                case Point(x=0, y=y):
                    print(f'Y={y}')
                case Point(x=x, y=0):
                    print(f'X={x}')
                case Point(1, y=1):
                    print('1, y=1')
                case Point():
                    print('Somewhere else')
                case A.B.C.D:
                    ...
                case _:
                    print('Not a point')
        """)
        target = canonical("""
            match point:
                case Point(x=0, y=0):
                    print('Origin')
                case Point(x=0, y=y):
                    print(f'Y={y}')
                case Point(x=x, y=0):
                    print(f'X={x}')
                case Point(1, y=1):
                    print('1, y=1')
                case Point():
                    print('Somewhere else')
                case A.B.C.D:
                    ...
                case _:
                    print('Not a point')
        """)
        self.assertAstEqualsSource(ast.parse(source), target)

    @unittest.skipUnless(sys.version_info >= (3, 10, 0),
                         "match statement introduced in Python 3.10")
    def test_match_guard(self):
        source = canonical("""
            match point:
                case Point(x, y) if x == y:
                    print(f'Y=X at {x}')
                case Point(x, y) if x in (1, 2, 3):
                    print(f'Not on the diagonal')
                case Point(x, y) if (x := x[:0]):
                    ...

        """)
        target = canonical("""
            match point:
                case Point(x, y) if x == y:
                    print(f'Y=X at {x}')
                case Point(x, y) if x in (1, 2, 3):
                    print(f'Not on the diagonal')
                case Point(x, y) if (x := x[:0]):
                    ...
        """)
        self.assertAstEqualsSource(ast.parse(source), target)

    @unittest.skipUnless(sys.version_info >= (3, 10, 0),
                         "match statement introduced in Python 3.10")
    def test_match_capture(self):
        source = canonical("""
            match point:
                case [Point(x1, y1), Point(x2, y2) as p2]:
                    print('p2')
                case (0 as z) | (1 as z) | (2 as z):
                    ...

        """)
        self.assertSrcRoundtrips(source)

    @unittest.skipUnless(sys.version_info >= (3, 10, 0),
                         "match statement introduced in Python 3.10")
    def test_match_or(self):
        source = canonical("""
            match point:
                case [x] | y:
                    ...
                case [x, y] | [z]:
                    ...
                case [x] as y:
                    ...
                case {0: [1, 2, {}] | True} | {1: [[]]} | {0: [1, 2, {}]} | [] | 'X' | {}:
                    ...
        """)
        target = canonical("""
            match point:
                case [x] | y:
                    ...
                case [x, y] | [z]:
                    ...
                case [x] as y:
                    ...
                case {0: [1, 2, {}] | True} | {1: [[]]} | {0: [1, 2, {}]} | [] | 'X' | {}:
                    ...
        """)
        self.assertAstEqualsSource(ast.parse(source), target)

    @unittest.skipUnless(sys.version_info >= (3, 10, 0),
                         "match statement introduced in Python 3.10")
    def test_match_nested(self):
        source = canonical("""
            match match:
                case case:
                    match match:
                        case case:
                            pass
        """)
        target = canonical("""
            match match:
                case case:
                    match match:
                        case case:
                            pass
        """)
        self.assertAstEqualsSource(ast.parse(source), target)

    @unittest.skipUnless(sys.version_info >= (3, 10, 0),
                         "match statement introduced in Python 3.10")
    def test_match_call(self):
        source = canonical("""
            match Seq():
                case bool(z):
                    y = 0
            match [match.group('grade'), match.group('material')]:
                case ['MD' | 'HD', 'SS' as code]:
                    print('You will get here')
        """)
        target = canonical("""
            match Seq():
                case bool(z):
                    y = 0
            match [match.group('grade'), match.group('material')]:
                case ['MD' | 'HD', 'SS' as code]:
                    print('You will get here')
        """)
        self.assertAstEqualsSource(ast.parse(source), target)

    @unittest.skipUnless(sys.version_info >= (3, 10, 0),
                         "match statement introduced in Python 3.10")
    def test_match_num(self):
        source = canonical("""
            match 3:
                case 0 | 1 | 2 | 3:
                    1

        """)
        target = canonical("""
            match 3:
                case 0 | 1 | 2 | 3:
                    1
        """)
        self.assertAstEqualsSource(ast.parse(source), target)

    def test_slicing(self):
        source = """
            x[1,2]
            x[...,...]
            x[1,...]
            x[...,3]
            x[:,:]
            x[:,]
            x[1,:]
            x[:,2]
            x[1:2,]
            x[3:4,...]
            x[5:6,7:8]
            x[1:2,3:4]
            x[5:6:7,]
            x[1:2:-3,]
            x[4:5:6,...]
            x[7:8:-9,...]
            x[1:2:3,4:5]
            x[6:7:-8,9:0]
            x[...,1:2]
            x[1:2,3:4]
            x[...,1:2:3]
            x[...,4:5:-6]
            x[1:2,3:4:5]
            x[1:2,3:4:-5]
        """
        self.assertAstRoundtrips(source)

    @unittest.skipIf(sys.version_info >= (3, 11),
                     "PEP 646 made a[x, *y] valid syntax in Python 3.11+")
    def test_starred_in_subscript(self):
        # On Python < 3.11, a[x, *y] is a SyntaxError so parentheses
        # must be preserved for the source to remain valid.
        self.assertSrcRoundtrips('a[(x, *y)]')
        self.assertSrcRoundtrips('a[(*x,)]')
        self.assertSrcRoundtrips('a[(x, *y, z)]')

    @unittest.skipIf(sys.version_info < (3, 11),
                     "PEP 646 unpacking syntax requires Python 3.11+")
    def test_starred_in_subscript_pep646(self):
        # On Python 3.11+, a[x, *y] is valid (PEP 646) so the
        # parenthesized form normalizes to the unparenthesized form.
        # AST structure is preserved either way.
        self.assertAstRoundtrips('a[(x, *y)]')
        self.assertAstRoundtrips('a[(*x,)]')
        self.assertAstRoundtrips('a[(x, *y, z)]')

    def test_string_with_quotes_in_method_call(self):
        source = '",".join(i for i in range(10))'
        self.assertAstRoundtrips(source)

    def test_non_string_leakage(self):
        source = '''
        tar_compression = {'gzip': 'gz', None: ''}
        '''
        self.assertAstRoundtrips(source)

    def test_fstring_trailing_newline_triple_quoted(self):
        # Triple-quoted f-strings with literal newlines normalize to
        # single-line with escape sequences (same as CPython's ast.unparse).
        # AST is preserved, but exact source form is not.
        source = '''
        x = f"""{host}\n\t{port}\n"""
        '''
        self.assertAstRoundtripsGtVer(source, (3, 6))

    def test_fstring_trailing_newline_escaped(self):
        source = '''
        if 1:
            x = f'{host}\\n\\t{port}\\n'
        '''
        self.assertSrcRoundtripsGtVer(source, (3, 6))

    def test_fstring_escaped_braces(self):
        source = '''
        x = f'{{hello world}}'
        '''
        self.assertSrcRoundtripsGtVer(source, (3, 6))
        source = '''
        x = f'{f.name}={{self.{f.name}!r}}'
        '''
        self.assertSrcRoundtripsGtVer(source, (3, 6))

    def test_fstring_debugging(self):
        source = """
        x = f'{5=}'
        y = f'{5=!r}'
        z = f'{3*x+15=}'
        f'{x=:}'
        f'{x=:.2f}'
        f'alpha α {pi=} ω omega'
        """
        self.assertAstRoundtripsGtVer(source, (3, 8))

    def test_docstring_function(self):
        source = '''
        def f(arg):
            """
            docstring
            """
            return 3
        '''
        self.assertSrcRoundtrips(source)

    def test_docstring_class(self):
        source = '''
        class Class:
            """
            docstring
            """
            pass
        '''
        self.assertSrcRoundtrips(source)

    def test_docstring_method(self):
        source = '''
        class Class:

            def f(arg):
                """
                docstring
                """
                return 3
        '''
        self.assertSrcRoundtrips(source)

    def test_docstring_module(self):
        source = '''
        """
        docstring1
        """


        class Class:

            def f(arg):
                pass
        '''
        self.assertSrcRoundtrips(source)

    @unittest.skipUnless(sys.version_info >= (3, 12, 0),
                         "type parameter introduced in Python 3.12")
    def test_type_parameter_function(self):
        source = '''
        def f[T](arg: T) -> T:
            return arg


        def f[*V](*args: *V) -> tuple[*V,]:
            return args


        def f[**P](*args: P.args, **kwargs: P.kwargs):
            pass
        '''
        self.assertSrcRoundtrips(source)

    @unittest.skipUnless(sys.version_info >= (3, 12, 0),
                            "type parameter introduced in Python 3.12")
    def test_type_parameter_class(self):
        source = '''
        class Class[T]:
            pass


        class Class[*V]:
            pass


        class Class[**P]:
            pass
        '''
        self.assertSrcRoundtrips(source)

    @unittest.skipUnless(sys.version_info >= (3, 12, 0),
                            "type alias statement introduced in Python 3.12")
    def test_type_alias(self):
        source = '''
        type A = int
        type B[T] = T
        type C[*V] = tuple[*V,]
        '''
        self.assertSrcRoundtrips(source)

    @unittest.skipUnless(sys.version_info >= (3, 12, 0),
                         "type parameter introduced in Python 3.12")
    def test_type_parameter_defaults_ast(self):
        tv = ast.TypeVar('T')
        tv.default_value = ast.Name(id='int', ctx=ast.Load())
        cls = ast.ClassDef(
            name='C', bases=[], keywords=[], body=[ast.Pass()],
            decorator_list=[], type_params=[tv],
        )
        self.assertAstEqualsSource(cls, 'class C[T = int]:\n    pass')

        tv_bound = ast.TypeVar('T', bound=ast.Name(id='int', ctx=ast.Load()))
        tv_bound.default_value = ast.Name(id='bool', ctx=ast.Load())
        ps = ast.ParamSpec('P')
        ps.default_value = ast.List(
            elts=[ast.Name(id='int', ctx=ast.Load())], ctx=ast.Load(),
        )
        tvt = ast.TypeVarTuple('Ts')
        tvt.default_value = ast.Starred(
            value=ast.Subscript(
                value=ast.Name(id='tuple', ctx=ast.Load()),
                slice=ast.Tuple(
                    elts=[ast.Name(id='int', ctx=ast.Load()), ast.Constant(Ellipsis)],
                    ctx=ast.Load(),
                ),
                ctx=ast.Load(),
            ),
            ctx=ast.Load(),
        )
        fn = ast.FunctionDef(
            name='f',
            args=ast.arguments(
                posonlyargs=[], args=[], kwonlyargs=[], kw_defaults=[], defaults=[],
            ),
            body=[ast.Pass()],
            decorator_list=[],
            type_params=[tv_bound, ps, tvt],
        )
        self.assertAstEqualsSource(
            fn,
            'def f[T: int = bool, **P = [int], *Ts = *tuple[int, ...]]():\n    pass',
        )

        tv_tuple = ast.TypeVar('T')
        tv_tuple.default_value = ast.Tuple(
            elts=[ast.Name(id='int', ctx=ast.Load()), ast.Name(id='str', ctx=ast.Load())],
            ctx=ast.Load(),
        )
        alias = ast.TypeAlias(
            name=ast.Name(id='A', ctx=ast.Store()),
            type_params=[tv_tuple],
            value=ast.Name(id='T', ctx=ast.Load()),
        )
        self.assertAstEqualsSource(alias, 'type A[T = (int, str)] = T')

    @unittest.skipUnless(sys.version_info >= (3, 13, 0),
                         "type parameter defaults introduced in Python 3.13")
    def test_type_parameter_defaults(self):
        source = '''
        class C[T = int]:
            pass


        def f[T: int = bool, **P = [int], *Ts = *tuple[int, ...]]():
            pass


        async def g[T: (int, str) = (int, str)]():
            pass


        type A[T = int] = list[T]
        type B[T = lambda: 1] = T
        '''
        self.assertAstRoundtrips(source)

    def test_do_not_add_excessive_parenthesis_in_keys_of_dict_literals(self):
        source = 'spam = {(3):4}'
        target = 'spam = {3: 4}'
        astor.to_source(ast.parse(source))
        self.assertAstEqualsSource(ast.parse(source), target)

        source = 'spam = {3:4}'
        target = 'spam = {3: 4}'
        astor.to_source(ast.parse(source))
        self.assertAstEqualsSource(ast.parse(source), target)

        source = 'spam = {(3.0):4}'
        target = 'spam = {3.0: 4}'
        astor.to_source(ast.parse(source))
        self.assertAstEqualsSource(ast.parse(source), target)

        source = 'spam = {3.0:4}'
        target = 'spam = {3.0: 4}'
        astor.to_source(ast.parse(source))
        self.assertAstEqualsSource(ast.parse(source), target)

        source = 'spam = {(3+4):4}'
        target = 'spam = {3 + 4: 4}'
        astor.to_source(ast.parse(source))
        self.assertAstEqualsSource(ast.parse(source), target)

        source = 'spam = {3+4:4}'
        target = 'spam = {3 + 4: 4}'
        astor.to_source(ast.parse(source))
        self.assertAstEqualsSource(ast.parse(source), target)

        source = 'spam = {(3).foo:4}'
        target = 'spam = {(3).foo: 4}'
        astor.to_source(ast.parse(source))
        self.assertAstEqualsSource(ast.parse(source), target)

    def test_type_comment_in_variable_declarations(self):
        source = """
        foo = 42  # type: int
        bar = BarObject()  # type: BarObject
        baz = ['a', 'b', 'c']  # type: List[str]
        """
        self.assertSrcRoundtrips(source)

    def test_type_comment_in_functions(self):
        source = """
        def func(foo):  # type: str
            pass


        async def bar(wait_until_complete):  # type: (bool) -> None
            pass


        def bar():  # type: () -> None
            pass


        def funcion(
            a,  # type: str
            b,  # type: bytes
        ):
            pass
        """
        self.assertSrcRoundtrips(source)

    def test_type_comment_in_statements(self):
        source = """
        for i in range(42):  # type: int
            pass
        for x, y in points:  # type: float, float
            pass
        async for j in range(10):  # type: int
            pass
        with open('/tmp/foo') as f:  # type: TextIO
            pass
        async with aio_open('/tmp/bar') as f:  # type: AsyncTextIOWrapper
            pass
        """
        self.assertSrcRoundtrips(source)

class StdlibRoundtripRegressionTestCase(unittest.TestCase, Comparisons):
    """Test cases derived from stdlib files that fail to round-trip.

    Each test targets a specific code pattern that causes astor's
    generated source to fail compilation or produce an incorrect AST.
    """

    maxDiff = None

    def assertGeneratedCompiles(self, srctxt):
        """Assert that source generated by astor can be compiled."""
        srctxt = canonical(srctxt)
        tree = ast.parse(srctxt)
        generated = astor.to_source(tree)
        compile(generated, '<test>', 'exec')

    def assertGeneratedCompilesFromTree(self, tree):
        """Assert that source generated from an AST can be compiled."""
        ast.fix_missing_locations(tree)
        generated = astor.to_source(tree)
        compile(generated, '<test>', 'exec')

    # -- F-string quote delimiter conflicts --
    # From: asyncio/__main__.py, test/test_posix.py, test/test_tabnanny.py,
    #       xml/dom/minidom.py
    # Bug: when f-string text contains both ' and ", astor picks a
    # single-char delimiter that conflicts with one of them.

    def test_fstring_both_quote_types(self):
        """F-string literal text containing both single and double quotes."""
        source = '''x = f"""it's "great" {v}"""'''
        self.assertGeneratedCompiles(source)

    def test_fstring_double_quote_in_text_with_expr(self):
        """F-string with " in text and a string-containing expression."""
        source = """x = f'"x{f("a")}'"""
        self.assertGeneratedCompiles(source)

    # -- F-string unescaped special characters --
    # From: http/client.py, test/test_xmlrpc.py

    def test_fstring_carriage_return(self):
        r"""F-string with \r\n: \r is not re-escaped in generated source."""
        source = r"x = f'{v}\r\n'"
        self.assertGeneratedCompiles(source)

    # From: multiprocessing/connection.py

    def test_fstring_null_byte(self):
        r"""F-string with \0: null byte is not re-escaped in generated source."""
        source = r'x = f"\0{v}"'
        self.assertGeneratedCompiles(source)

    # -- Docstring handling in non-function bodies --
    # From: ctypes/__init__.py
    # Bug: body() treats the first Expr(Constant(str)) in any compound
    # statement as a docstring, but this is only valid for
    # function/class/module bodies.

    def test_string_in_if_body(self):
        """String expression as first statement in if-body is not a docstring."""
        source = '''
        if x:
            """A"""
            y = 1
        '''
        self.assertGeneratedCompiles(source)

    # -- Docstring ending with double-quote --
    # From: test/test_gdb.py
    # Bug: when a docstring value ends with ", wrapping in """ produces
    # """...X"""" where the trailing " starts an unclosed string literal.

    def test_docstring_ending_with_double_quote(self):
        """Docstring whose value ends with a " character."""
        source = r'''
        def assertEndsWith(self, actual, exp_end):
            """Ensure that the given "actual" string ends with "exp_end\""""
            pass
        '''
        self.assertGeneratedCompiles(source)

    # -- Positional-only parameter default assignment --
    # From: test/inspect_fodder.py
    # Bug: visit_arguments miscalculates default offset when posonlyargs
    # exist without defaults, shifting defaults onto wrong params.

    def test_posonly_params_with_regular_defaults(self):
        """Positional-only params without defaults + regular params with defaults."""
        source = 'def f(a, /, b, c=1, d=2): pass'
        self.assertAstRoundtrips(source)

    # -- F-string expression with conflicting quotes --
    # From: test/test_fstring.py
    # Bug: f-string expression containing a string with ' gets rendered
    # with " around it, but the f-string itself also uses " delimiter.

    def test_fstring_expr_with_apostrophe(self):
        """F-string expression containing a string with an apostrophe."""
        source = """f"{'''it's'''}" """
        self.assertGeneratedCompiles(source)

    # -- F-string with surrogate codepoints --
    # From: test/test_pathlib.py (3.11+)
    # Bug: surrogate codepoints (U+D800–U+DFFF) in f-string literal text
    # were emitted as raw characters which can't be encoded to UTF-8.

    def test_fstring_surrogate(self):
        r"""F-string with \udfff surrogate in literal text."""
        source = r"x = f'{v}\udfff'"
        self.assertGeneratedCompiles(source)

    # -- F-string with dict/set literal expression --
    # From: test/test_fstring.py (3.10+)
    # Bug: f-string containing a dict comprehension like f'{ {x: y ...}}'
    # was emitted as f'{{x: y ...}}' where {{ is an escaped literal brace.

    def test_fstring_dict_expression(self):
        """F-string with dict comprehension expression."""
        source = "x = f'result={ {k: v for k, v in items}}'"
        self.assertAstRoundtrips(source)

    def test_fstring_set_expression(self):
        """F-string with set literal expression."""
        source = "x = f'result={ {1, 2, 3}}'"
        self.assertAstRoundtrips(source)

    # -- Nested MatchOr patterns --
    # From: test/test_patma.py (3.10+)
    # Bug: nested MatchOr like (0 | 1) | 2 was emitted without parens
    # as 0 | 1 | 2, flattening the AST structure.

    @unittest.skipUnless(sys.version_info >= (3, 10, 0),
                         "match statement introduced in Python 3.10")
    def test_nested_match_or(self):
        """Nested MatchOr must be parenthesized to preserve AST structure."""
        source = canonical("""
            match x:
                case (0 | 1) | 2:
                    pass
        """)
        self.assertSrcRoundtrips(source)

    @unittest.skipUnless(sys.version_info >= (3, 10, 0),
                         "match statement introduced in Python 3.10")
    def test_right_nested_match_or(self):
        """Right-nested MatchOr: 0 | (1 | 2)."""
        source = canonical("""
            match x:
                case 0 | (1 | 2):
                    pass
        """)
        self.assertSrcRoundtrips(source)

    # -- MatchMapping key precedence --
    # From: test/test_patma.py (3.10+)
    # Bug: complex number keys in mapping patterns got wrapped in
    # parentheses like {(-0-0j): ...} which is invalid pattern syntax.

    @unittest.skipUnless(sys.version_info >= (3, 10, 0),
                         "match statement introduced in Python 3.10")
    def test_match_mapping_complex_key(self):
        """Complex number as mapping pattern key must not be parenthesized."""
        source = canonical("""
            match x:
                case {-0 - 0j: v}:
                    pass
        """)
        self.assertAstRoundtrips(source)


if __name__ == '__main__':
    unittest.main()
