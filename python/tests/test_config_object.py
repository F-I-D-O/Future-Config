"""Counterpart of `cpp/test/config_object_test.cpp`."""

from common import parse_yaml


def test_object_in_object():
    config = parse_yaml("""{
            test: {
                test2: 3
            }
        }
    """)

    test = config.get_object("test")
    test2 = test.get("test2", int)

    assert test2 == 3
