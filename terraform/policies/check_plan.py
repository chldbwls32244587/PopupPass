import copy
import ipaddress
import json
import sys


def managed_resources(module):
    yield from (r for r in module.get("resources", []) if r["mode"] == "managed")
    for child in module.get("child_modules", []):
        yield from managed_resources(child)


def check(plan):
    approved = ipaddress.ip_network(plan["variables"]["admin_cidr"]["value"])
    resources = list(managed_resources(plan["planned_values"]["root_module"]))
    ingress = [rule for r in resources if r["type"] == "cloudstack_firewall"
               for rule in r["values"]["rule"]]
    forwards = [rule for r in resources if r["type"] == "cloudstack_port_forward"
                for rule in r["values"]["forward"]]

    violations = []
    if (
        approved.version != 4
        or approved.prefixlen < 16
        or len(ingress) != 1
        or ingress[0]["protocol"].lower() != "tcp"
        or list(map(str, ingress[0]["ports"])) != ["2201"]
        or {ipaddress.ip_network(cidr) for cidr in ingress[0]["cidr_list"]} != {approved}
    ):
        violations.append("P01")
    if (
        len(forwards) != 1
        or forwards[0]["protocol"].lower() != "tcp"
        or str(forwards[0]["public_port"]) != "2201"
        or str(forwards[0]["private_port"]) != "22"
    ):
        violations.append("P02")
    return violations


def self_test():
    plan = {
        "variables": {"admin_cidr": {"value": "192.0.2.10/32"}},
        "planned_values": {"root_module": {"resources": [
            {"mode": "managed", "type": "cloudstack_firewall",
             "values": {"rule": [
                 {"protocol": "tcp", "ports": ["2201"], "cidr_list": ["192.0.2.10/32"]}
             ]}},
            {"mode": "managed", "type": "cloudstack_port_forward",
             "values": {"forward": [
                 {"protocol": "tcp", "public_port": 2201, "private_port": 22}
             ]}},
        ]}},
    }
    open_ssh = copy.deepcopy(plan)
    open_ssh["planned_values"]["root_module"]["resources"][0]["values"]["rule"][0]["cidr_list"] = ["0.0.0.0/0"]
    expose_db = copy.deepcopy(plan)
    expose_db["planned_values"]["root_module"]["resources"][1]["values"]["forward"].append(
        {"protocol": "tcp", "public_port": 5432, "private_port": 5432}
    )
    for label, example, expected in [
        ("정상 샘플 통과", plan, []),
        ("공개 SSH 차단", open_ssh, ["P01"]),
        ("DB 외부 포워딩 차단", expose_db, ["P02"]),
    ]:
        if check(example) != expected:
            raise RuntimeError(f"실패: {label}")
        print(f"검증 완료: {label}")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    else:
        try:
            violations = check(json.load(sys.stdin))
        except (KeyError, TypeError, ValueError, AttributeError):
            sys.exit("정책 검사 중단: plan에 필요한 값이 없거나 형식이 올바르지 않습니다.")
        print("P01 승인 CIDR의 SSH 인바운드:", "FAIL" if "P01" in violations else "PASS")
        print("P02 TCP 2201→22 포워딩 한 건:", "FAIL" if "P02" in violations else "PASS")
        sys.exit(bool(violations))
