import io
import unittest
from unittest.mock import patch

import encrypt
import yaml


class SecretTests(unittest.TestCase):
    def test_valid_secret_and_aliases(self):
        doc, fields = encrypt.load_secret(b'apiVersion: v1\nkind: Secret\ndata: &values\n  key: dmFsdWU=\nstringData: *values\n')
        self.assertEqual(fields, ['data', 'stringData'])
        dumped = yaml.dump(doc, Dumper=encrypt.NoAliasDumper)
        self.assertNotIn('*', dumped)
        self.assertNotIn('&', dumped)

    def test_reject_invalid_inputs(self):
        cases = [
            b'apiVersion: v1\nkind: ConfigMap\ndata: {key: value}',
            b'apiVersion: v1\nkind: Secret\ndata: {key: value, key: other}',
            b'apiVersion: v1\nkind: Secret\ndata: {key: null}',
            b'apiVersion: v1\nkind: Secret\ndata: {}',
            b'apiVersion: v1\nkind: Secret\nsops: {}\ndata: {key: value}',
            b'apiVersion: v1\nkind: Secret\ndata: {key: value}\n---\nkind: Secret',
        ]
        for case in cases:
            with self.subTest(case=case), self.assertRaises((ValueError, yaml.YAMLError)):
                encrypt.load_secret(case)

    def test_failure_does_not_write_stdout(self):
        recipient = 'age1' + 'q' * 58
        input_stream = io.TextIOWrapper(io.BytesIO(b'apiVersion: v1\nkind: Secret\nstringData: {key: test}\n'))
        output = io.TextIOWrapper(io.BytesIO())
        with patch('sys.argv', ['encrypt']), patch('builtins.open', return_value=io.StringIO(recipient)), \
             patch('sys.stdin', input_stream), patch('sys.stdout', output), \
             patch('sys.stderr', new_callable=io.StringIO), patch('encrypt.subprocess.run') as run:
            run.return_value.returncode = 0
            run.return_value.stdout = b'stringData: {key: plaintext}\nsops: {}\n'
            self.assertEqual(encrypt.main(), 1)
            self.assertEqual(output.buffer.getvalue(), b'')


if __name__ == '__main__':
    unittest.main()
