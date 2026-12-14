import pytest
from defusedxml.ElementTree import fromstring
from defusedxml.common import EntitiesForbidden

def test_normal_soap():
    root = fromstring('<Envelope><Body><LoginProfile /></Body></Envelope>')
    assert root[0][0].tag == "LoginProfile"

def test_reject_entity():
    with pytest.raises(EntitiesForbidden):
        fromstring('<!DOCTYPE a [<!ENTITY x "test">]><a>&x;</a>')
