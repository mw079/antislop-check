; null: null
; print: Console\.(Error\.)?Write\w*
; exact: \.Be\(|\bSame\(
; mock: \bnew Mock<|\bSubstitute\.For
; skip: Assert\.(Ignore|Inconclusive|Skip)
; skipped: \[(\w+(\(.*\))?, *)*(Ignore|Explicit)\b|\bSkip *=
; setup: \[SetUp\]
; debug: Debugger\.(Break|Launch)\(\);
; plumbing: NotNull\(
; wait: Delay
; declare: var|const|using
; implied: \bExpectedException
; vague: (?:System\.)?Exception
; wraps: throw
; anything: \b(object|dynamic)\b

[(comment) (documentation_comment)] @comment
(method_declaration name: (identifier) @function.name body: [(block) (arrow_expression_clause)] @function.body) @function
(_ name: (identifier) @scope.name body: (declaration_list) @scope.body) @scope
((method_declaration (attribute_list) @_a name: (identifier) @test.name body: [(block) (arrow_expression_clause)] @test.body) @test (#match? @_a "^\\[\\w*(Fact|Theory|Test|TestCase|TestMethod)\\b"))
((invocation_expression function: (_) @_f) @assert (#match? @_f "^(\\w*Assert\\.|.*\\.Should|.*\\.Verify$)"))
(try_statement body: (_) @handler.tried (catch_clause . (block) @handler.body) @handler)
(try_statement body: (_) @handler.tried (catch_clause (catch_declaration type: (_) @_t) . body: (block) @handler.body) @handler (#match? @_t "^(System\\.)?Exception$"))
((preproc_pragma) @silenced (#match? @silenced "^#?pragma warning disable\\s*$"))
((method_declaration (modifier) @_m name: (_) @reachable) (#match? @_m "public|protected|internal|override|partial"))
[(method_declaration (attribute_list) name: (_) @reachable) (method_declaration (explicit_interface_specifier) name: (_) @reachable)]
((method_declaration name: (_) @reachable) (#eq? @reachable "Main"))
(block [(return_statement) (throw_statement) (continue_statement) (break_statement)] . [(expression_statement) (local_declaration_statement) (if_statement) (return_statement)] @unreachable)
