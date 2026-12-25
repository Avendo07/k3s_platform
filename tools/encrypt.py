#!/usr/bin/env python3
"""Encrypt a single Kubernetes Secret without writing plaintext to disk."""
import argparse
import re
import subprocess
import sys

import yaml
from yaml.constructor import ConstructorError


class UniqueLoader(yaml.SafeLoader):
    pass


def mapping(loader, node, deep=False):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if not isinstance(key, str) or key in result:
            raise ConstructorError(None, None, "mapping keys must be unique strings", key_node.start_mark)
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)


class NoAliasDumper(yaml.SafeDumper):
    def ignore_aliases(self, data):
        return True


def load_secret(raw):
    doc = yaml.load(raw, Loader=UniqueLoader)
    if not isinstance(doc, dict) or doc.get("apiVersion") != "v1" or doc.get("kind") != "Secret":
        raise ValueError("input must be one v1 Secret")
    if "sops" in doc:
        raise ValueError("input already contains SOPS metadata")
    fields = [field for field in ("data", "stringData") if field in doc]
    if not fields:
        raise ValueError("Secret must contain data or stringData")
    for field in fields:
        values = doc[field]
        if not isinstance(values, dict) or not values:
            raise ValueError(f"{field} must be a non-empty mapping")
        if any(not isinstance(value, str) or not value for value in values.values()):
            raise ValueError(f"{field} values must be non-empty strings")
    return doc, fields


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", default="-", help="YAML file inside container, or - for stdin")
    args = parser.parse_args()
    try:
        with open("/recipient/sops-age.pub", encoding="ascii") as f:
            recipient = f.read().strip()
        if not re.fullmatch(r"age1[023456789acdefghjklmnpqrstuvwxyz]{58}", recipient):
            raise ValueError("recipient must be a single age public key")
        if args.input == "-":
            raw = sys.stdin.buffer.read()
        else:
            with open(args.input, "rb") as f:
                raw = f.read()
        doc, fields = load_secret(raw)
        # Reserialize the validated document so YAML aliases cannot escape the
        # selected fields in SOPS's parser.
        canonical = yaml.dump(doc, Dumper=NoAliasDumper, allow_unicode=True, sort_keys=False).encode()
        result = subprocess.run(
            ["sops", "encrypt", "--age", recipient, "--encrypted-regex", "^(data|stringData)$",
             "--input-type", "yaml", "--output-type", "yaml", "/dev/stdin"],
            input=canonical, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
        )
        if result.returncode:
            raise ValueError("SOPS encryption failed; check the recipient and input")
        encrypted = yaml.load(result.stdout, Loader=UniqueLoader)
        if not isinstance(encrypted, dict) or not isinstance(encrypted.get("sops"), dict):
            raise ValueError("SOPS did not return metadata")
        for field in fields:
            values = encrypted.get(field)
            if not isinstance(values, dict) or values.keys() != doc[field].keys() or any(
                not isinstance(value, str) or not value.startswith("ENC[") for value in values.values()
            ):
                raise ValueError("SOPS did not encrypt every selected value")
        sys.stdout.buffer.write(result.stdout)
    except (OSError, UnicodeError, ValueError, yaml.YAMLError) as exc:
        # Parser errors can contain plaintext snippets; never print them.
        print("encryption failed: " + (str(exc) if isinstance(exc, ValueError) else "invalid input or inaccessible file"), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
