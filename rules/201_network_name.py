import re

from nac_validate import RuleBase

NAME = re.compile(r"^[A-Z][A-Z0-9]{1,15}-[0-9]{2}$")


class Rule(RuleBase):
    id = "201"
    description = "Network names follow the site naming standard CITY-NN (e.g. LEEDS-01)"
    severity = "HIGH"

    @classmethod
    def match(cls, data):
        results = []
        for d in (data.get("meraki") or {}).get("domains") or []:
            for o in d.get("organizations") or []:
                for n in o.get("networks") or []:
                    name = str(n.get("name", ""))
                    if not NAME.match(name):
                        results.append(f"meraki.domains.organizations.networks.name - {name!r} does not match CITY-NN")
        return results
