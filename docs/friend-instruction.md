# Switching an accepted client's internet policy

[Русский](friend-instruction.ru.md) · [Native routing guide](netcraze-ui.md)

Use this only after the operator has configured and verified policies for your selected device. The names below are examples, not settings to create automatically. Your installation may have one, two or three profiles; use only the accepted ones.

| Intended mode | Example policy |
|---|---|
| Primary profile | `CLIENT-PROFILE-A` |
| First fallback, if configured | `CLIENT-PROFILE-B` |
| Second fallback, if configured | `CLIENT-PROFILE-C` |
| Ordinary direct path | The operator-confirmed direct/Default policy |

In the router's client settings, select the policy for **that registered client only**. Do not assign the whole segment or alter the policy's connection list. Fallback profile names do not mean automatic failover between separate policies.

If the primary profile is unavailable, choose an accepted fallback. To return to direct Internet, use the policy the operator confirmed is direct. Default may include explicitly configured proxy fallbacks, so its name alone is not a direct-path guarantee.

Check the websites/apps you actually use and their DNS/HTTPS behavior. An IP-check website is only additional evidence: equal IPs do not establish a fault, and different IPs do not prove the intended policy. Some destinations may intentionally bypass VPN through local direct-routing rules.

Do not change Proxy interfaces, policy contents, Default priorities, USB, Entware/Xray, subscription source or firewall settings. Do not unplug the Entware USB drive. Do not send subscription links, screenshots of credentials or raw logs to public issues.

If the selected client's Internet fails, switch that client to its accepted direct policy and test again. If direct also fails, preserve the router settings and ask the operator to check ordinary connectivity. Keep other clients on their accepted policies.
