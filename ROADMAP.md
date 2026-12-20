# Roadmap

## 0.4.0 release candidate

- [x] Per-profile VPN server selection and simultaneous paths on a single subscription
- [x] Categorized presets and observed routes for programs, folders and sites
- [x] Shared connection samples, dialog cleanup and local UI stall diagnostics
- [x] Preview overlapping TUN entries and open either profile from the overview
- [x] Per-node latency history, unanswered probes, current rates and filtered live connections
- [x] Adaptive dashboard, saved layout and a narrower window with scrolling
- [x] Local program and destination preview with cached rule sets, live matches and profile editing
- [x] Ordered, opt-in failover for manual and pinned VPN servers with guarded return to primary
- [x] Recheck active routes after Windows resume or network changes
- [x] Local switch history, outage diagnostics and isolated checks of unsaved backup choices
- [x] Last verified exit IP and timestamp, inspect a connection in the route checker
- [ ] Verify on Windows with TUN and a real subscription. Compare two simultaneous app routes,
      confirm per-server traffic, test the disappearance of a pinned server and reconnect after sleep.
- [ ] Run a long session with large subscriptions. Check UI stall logs and memory after repeated
      open/close cycles, network changes and subscription updates.

## Next priorities

1. Validate narrow screens at several Windows scaling levels, including the settings and server dialogs.
2. Collect feedback on route prediction and network events during real sessions.
3. Validate failover and recovery on real Wi-Fi, Ethernet and sleep transitions with long-running sessions.
4. Isolate Windows-specific networking and process discovery before the platform work below.

## Earlier milestones

- [x] Routing mode: the whole PC by rules on top of any VPN client (sing-box TUN)
- [x] Unified profiles: sites, programs, folders and subnets, each profile with its target (your server, VPN, direct)
- [x] Self-update for both the installer and the portable build
- [x] Settings: theme, scale, start options; quick start on first run; the server is optional
- [ ] Fresh screenshots, README and social images (last, after all features)

## Next

- [x] Sharing your server: invite links or codes for friends (their own key, no SSH or root), and an admin panel
      to add, rename, pause, remove people and see their traffic
- [x] Built-in VPN client: servers from a subscription link (VLESS/Reality, VMess, Trojan, Hysteria2, TUIC,
      Shadowsocks), so a separate VPN client is optional
- [x] Server ping (a real request through each server, real exit country), filters and sorting: latency and availability of each server, pick the fastest

## Later

- [ ] Android
- [ ] Linux
- [ ] macOS
- [ ] iOS (iPhone), after the other ports
