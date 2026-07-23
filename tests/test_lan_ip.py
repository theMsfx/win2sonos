import ipaddress

from win2sonos.util import get_lan_ip


def test_lan_ip_is_valid_ipv4():
    ip = get_lan_ip("192.0.2.10")
    addr = ipaddress.ip_address(ip)
    assert addr.version == 4
    assert not addr.is_loopback
