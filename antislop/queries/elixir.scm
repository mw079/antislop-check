; null: nil
; empty: :ok
; print: IO\.(puts|inspect)
; raise: raise
; mock: \bwith_mocks?\b
; skips_all: \s*@moduletag\b.*\bskip\b
; skipped: @tag\b.*\bskip\b
; suppress: credo:disable-for-(?:this-file|next-line)$
; debug: (require IEx; *)?(require )?IEx\.pry\(?\)?|dbg\(.*\)|IO\.inspect\(.*\)
; nests: if|unless|case|cond|for|with|try|receive
; declare: def|alias
; assigns: binary_operator

(comment) @comment
((call target: (identifier) @_d (arguments . [(call target: (_) @function.name (arguments)? @function.parameters)
  (binary_operator left: (call target: (_) @function.name (arguments)? @function.parameters)) (identifier) @function.name]) (do_block) @function.body) @function (#any-of? @_d "def" "defp"))
((call target: (identifier) @_d (arguments . (alias) @scope.name) (do_block) @scope.body) @scope (#eq? @_d "defmodule"))
((call target: (identifier) @_d (arguments . (string) @scope.name) (do_block) @scope.body) @scope (#eq? @_d "describe"))
((call target: (identifier) @scope.name (do_block) @scope.body) @scope (#eq? @scope.name "setup"))
((call target: (identifier) @_d (arguments . (string) @test.name) (do_block) @test.body) @test (#eq? @_d "test"))
((unary_operator) @test.mark . (call target: (identifier) @_d (arguments . (string) @test.name) (do_block) @test.body) @test (#eq? @_d "test"))
((call target: (identifier) @_f) @assert (#match? @_f "^(assert|refute|flunk)"))
((call target: (identifier) @_t (do_block (rescue_block (stab_clause left: (arguments . (identifier) .) right: (body) @handler.body) @handler)) @handler.tried) (#any-of? @_t "try" "def" "defp"))
((call target: (identifier) @_a (arguments . (alias) @imported .)) (#eq? @_a "alias"))
((call target: (identifier) @_a (arguments [(_ right: (tuple (alias) @imported)) (keywords (pair value: (alias) @imported))])) (#eq? @_a "alias"))
((call target: (identifier) @_d (arguments . [(call target: (_) @reachable) (binary_operator left: (call target: (_) @reachable)) (identifier) @reachable])) (#eq? @_d "def"))
