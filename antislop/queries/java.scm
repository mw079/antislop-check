; null: null
; print: System\.(out|err)\.\w+|\w+\.printStackTrace
; exact: assertSame
; module_mock: @Mock(ito)?Bean\b
; mock: \bmock(Static|Construction)\(
; skipped: @(Disabled|Ignore)\b|@Test\(.*enabled *= *false
; skip: (Assumptions\.|Assume\.)?assumeTrue\(false
; setup: @Before(Each|All|Class)?\b
; plumbing: NotNull\(
; declare: var|final
; implied: \bexpected *=
; vague: Exception|Throwable
; wraps: throw
; anything: \bObject\b

[(line_comment) (block_comment)] @comment
(method_declaration name: (identifier) @function.name body: (block) @function.body) @function
(class_declaration name: (identifier) @scope.name body: (class_body) @scope.body) @scope
((method_declaration (modifiers) @_m name: (identifier) @test.name body: (block) @test.body) @test (#match? @_m "@(\\w*Test)\\b"))
((method_invocation name: (identifier) @_n) @assert (#match? @_n "^(assert|fail|verify)"))
(_ body: (_) @handler.tried (catch_clause (catch_formal_parameter (catch_type) @_t) body: (block) @handler.body) @handler (#match? @_t "^(Runtime)?Exception$|^Throwable$"))
(_ body: (_) @handler.tried (catch_clause body: (block) @handler.body) @handler (#not-match? @handler.body "return\\s+[^;\\s]"))
((annotation name: (identifier) @_n arguments: (_) @_a) @silenced (#eq? @_n "SuppressWarnings") (#match? @_a "\"all\""))
((method_declaration (modifiers) @_m name: (_) @reachable) (#match? @_m "@|public|protected"))
(_ [(superclass) (super_interfaces)] body: [(class_body (method_declaration name: (_) @reachable)) (enum_body (_ (method_declaration name: (_) @reachable)))])
(interface_body (method_declaration name: (_) @reachable))
(import_declaration (scoped_identifier name: (identifier) @imported) .)
