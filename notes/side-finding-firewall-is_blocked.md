# Side finding (not performance): qubes-firewall compares port ranges as strings when deciding which existing connections to cut

- Code: qubes-core-agent-linux main 573c5c057134, `qubesagent/firewall.py:249-253` (`is_blocked()`), used at
  `:638-642` to `conntrack -D` existing connections after a qube's firewall rules change (added for
  QubesOS/qubes-issues#8212).
- `rule_port_range[0] <= con_dport <= rule_port_range[1]` compares *strings* (`"100" <= "1500" <= "200"` is True).
- Source-bound test (real upstream method, stubbed `dns_addresses`), run 2026-12-08 on the AWS host:
    rule accept tcp 100-200, existing connection to port 150:  is_blocked=False (expected False)
    rule accept tcp 100-200, existing connection to port 1500: is_blocked=False (expected True)
    rule accept tcp 100-200, existing connection to port 99:   is_blocked=True  (expected True)
    rule accept tcp 100-200, existing connection to port 250:  is_blocked=True  (expected True)
    rule accept tcp 100-200, existing connection to port 1000: is_blocked=False (expected True)
- Possible effect (NOT demonstrated live): after restricting a qube to a port range, some already-open
  connections to ports outside the range may survive the cleanup; new connections are still filtered by
  nftables with numeric ranges. Conversely a drop rule with a range can cut connections it should not.
- Fix: compare `int()` values. Evidence tier: source-bound unit test only; no live trace; no security impact
  claimed until demonstrated end to end (AGENTS.md claim bar).
