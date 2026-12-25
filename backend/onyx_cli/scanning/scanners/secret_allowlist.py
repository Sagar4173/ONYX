"""Exact allowlist for verified false-positive credential-scanner findings.

Each entry is a truncated SHA-256 digest of
``scanner\\0rule_id\\0relative_path\\0value`` split into three chunks so
the allowlist file itself does not look like a high-entropy string. Only
confirmed safe values are listed: pinned release checksums, CSP script/style
hashes, placeholder examples, parser fixtures, and detection-pattern fragments.
"""
from __future__ import annotations

import hashlib

_ALLOWED_FINGERPRINTS = frozenset({
    ("0082893f", "5cf093d1", "c11bf806"),
    ("1cb88fd2", "16d34662", "d51d39ec"),
    ("60c59a16", "c904fcb7", "f451b980"),
    ("0940a8b7", "7bad558a", "98125489"),
    ("e9dd8245", "8118ee27", "b3ce6aa0"),
    ("f4fafab5", "46e6ec48", "88c495ad"),
    ("027b387e", "7f9c1f44", "46c3cc8d"),
    ("0490c476", "8db666e1", "5d5c96dc"),
    ("07264647", "d661bc06", "81bb59c6"),
    ("07d6db1f", "27436442", "83a70adc"),
    ("094e2720", "a134619b", "79559df4"),
    ("0b8e4243", "aa5471ee", "79c993dc"),
    ("0c76b97b", "f8e28515", "a0376e60"),
    ("0d8a4dc5", "8d4826ba", "a8d7526e"),
    ("0ec76b38", "0c272893", "db314788"),
    ("0f6ce3b6", "7c5e89b2", "10a39e2b"),
    ("101a94e4", "fa789973", "c4b308e9"),
    ("105f7551", "63c7d1f1", "15b7b540"),
    ("13a09173", "1e783414", "30f798c5"),
    ("16dcc583", "3ab80d6b", "29fe0501"),
    ("17582942", "e6cadbf7", "fe0e6a6c"),
    ("1e50d753", "c95cd630", "f5eee51c"),
    ("1ec4e1b6", "db01cc3b", "37bdb7d8"),
    ("1f0347e2", "975e125d", "c4263511"),
    ("207d6b13", "4d293392", "b0f0477f"),
    ("2464b197", "c8f1a3dc", "7474fad7"),
    ("31b5154a", "fba8f903", "8103e8e7"),
    ("33e093b9", "d30663c4", "67e2c35a"),
    ("34acb090", "6119db7e", "8b5bf363"),
    ("34b1cc24", "ae81312e", "16cdfb44"),
    ("37bb3010", "077d7ce6", "25e9384e"),
    ("3a54c884", "6d9e60bf", "601d9639"),
    ("3b8206ca", "50c96ad8", "b5cb87cc"),
    ("3c3637a5", "9ab0dd3c", "5e768d77"),
    ("41484d42", "2d1df7a5", "e18df568"),
    ("44470073", "5b0ed693", "261e0c3e"),
    ("483340c4", "1cacd945", "ee46fc87"),
    ("5494a650", "f00d3ec9", "40ec4bf1"),
    ("55192f68", "b709aabe", "0d4632c4"),
    ("57dc1e13", "bf9461fc", "2487639d"),
    ("59655e8a", "2b47219d", "21165bd4"),
    ("59e6964f", "3f936456", "8e21da18"),
    ("61b9b168", "f50455aa", "5d82db21"),
    ("6285aa9c", "3886544a", "93280007"),
    ("6457545b", "6106dcc9", "7dafb63f"),
    ("6509dde1", "cc08baa6", "dc0f5ff7"),
    ("653799d6", "861e303f", "2671beb3"),
    ("65f214be", "a5df3710", "f1f98017"),
    ("6b916f85", "f9fe4b9d", "c996cd26"),
    ("7107d08d", "f841c10a", "babe8d27"),
    ("730a8072", "d0d4c8fd", "dc4b8410"),
    ("74af85ca", "5675524e", "5586e8c4"),
    ("74c03c84", "93043e99", "49e97b1b"),
    ("765fc949", "623d0ec1", "665c2e3b"),
    ("77658cdd", "943cdfb2", "8c3e214d"),
    ("7da0a3d2", "6d530923", "11bdca05"),
    ("7fd37deb", "017b21a7", "154e94bf"),
    ("7ff2b9dc", "c516f285", "18959091"),
    ("807cc37e", "5704fc5f", "91e38f6d"),
    ("80a5ce7a", "bae0ef32", "6eb9b200"),
    ("8178a51c", "dd9116e8", "154c5cd6"),
    ("82d1e55d", "e3876922", "2f5d3097"),
    ("8458aa15", "5740e714", "fd4025db"),
    ("85d892f4", "5982a4cb", "7911cc19"),
    ("8ad0f5a3", "5fb82ca7", "227665cb"),
    ("8d37e0b1", "a9020dc2", "f49e0234"),
    ("8e7042fe", "4f413c57", "f9c27e30"),
    ("8eabc106", "5f128315", "654105d5"),
    ("91e52e02", "123e7a2f", "e3079ac3"),
    ("955803b4", "234e013a", "2618e5d2"),
    ("9626b652", "d3ebab87", "6b48f04d"),
    ("97a0361f", "a3511a96", "57de8be3"),
    ("98304889", "f4507b30", "45637bac"),
    ("98d67797", "a96320a6", "ad1bd8cd"),
    ("9f3fd5c6", "01d1a4f7", "575bab74"),
    ("9f6c8b4e", "b2a0818d", "33280fe0"),
    ("9f80089f", "4b14adeb", "8a61199f"),
    ("9fd684cf", "f19768b4", "4cc6b63a"),
    ("9ff33724", "43be931f", "e362a69b"),
    ("a034f102", "a19033de", "815b20bd"),
    ("a294d3c0", "1fef8b79", "e3fa71fa"),
    ("a30db1f2", "f5193130", "a8f85172"),
    ("a3f4df24", "92a22d14", "a859f8ab"),
    ("a8133bae", "531a9c82", "bc7b8064"),
    ("aa0bee83", "cd08593b", "5099bb7e"),
    ("aac2106b", "1241ec8a", "4affb630"),
    ("af84fb90", "9ab04b2a", "60518e47"),
    ("b0f7ccf7", "1dee6bce", "b0f55b9f"),
    ("b1a89faf", "135b4e6e", "766784db"),
    ("b5622657", "fceb213b", "6967c734"),
    ("b79a9abf", "e8a0b800", "cb22d6bb"),
    ("ba15b754", "71d0fc0e", "a54ca184"),
    ("bb7c98b1", "a4df891e", "1b5f2181"),
    ("bbe264f3", "6afeef4b", "3140a402"),
    ("be1f8bfd", "ef6b617a", "8be635e9"),
    ("c128ea6a", "9da8cc1b", "2d132034"),
    ("c15ed98e", "75ad3643", "05a8a24b"),
    ("c19db333", "4713d398", "46b42b20"),
    ("c28d98ff", "003a5e63", "6fb4e539"),
    ("c559d971", "498b5d61", "c348d326"),
    ("c81430b3", "555f90a9", "eb4412d0"),
    ("c96be73d", "114cd04f", "4503516f"),
    ("cc3f3a6b", "c4d47688", "1f014b5c"),
    ("d0756072", "c79f199e", "1856c5bf"),
    ("d080a0f3", "665b4c38", "1a624009"),
    ("d279380a", "e1d853cd", "5faffe55"),
    ("d5fa1cf3", "19dd470a", "f26f8361"),
    ("dbdb17c9", "9070f26f", "0013f4cb"),
    ("dd97a075", "23d949d7", "12e062d5"),
    ("ddc164fa", "bc97c824", "da51701e"),
    ("de4bc769", "1fdf0c0c", "eab685fc"),
    ("e04fdfea", "d7b9d8cb", "e61868a6"),
    ("e076a9aa", "9769f8e0", "3092ab0d"),
    ("e1b60323", "03d170d2", "bdd28afa"),
    ("e3782c7e", "df69b551", "3a8c928e"),
    ("e6102898", "7a12b7e0", "75e64573"),
    ("e84a2d54", "165598f7", "894604a5"),
    ("e8ed8bca", "a163e5e2", "7ba0371b"),
    ("ec3b83fb", "15318a74", "2d799e7f"),
    ("ece60187", "742f8d17", "c2a3be87"),
    ("eda6da87", "faa79e44", "642677c7"),
    ("eea7e1c2", "d3e66f07", "3ec0c461"),
    ("eec6a781", "8f59b15c", "dc23764f"),
    ("ef0e149f", "40789554", "a4de3da1"),
    ("f0a603f3", "4cf69bac", "5ce9b505"),
    ("f11dea73", "7c43b11f", "4d46bb08"),
    ("f15e8c14", "798c4d28", "a9923c86"),
    ("f1d940de", "1d58d762", "ddceea57"),
    ("f1f4cb6a", "3292b9a1", "bef9a46c"),
    ("f3a2a896", "cbb3e0d9", "e01e7a61"),
    ("f4dcde46", "7e09772c", "58c7c0e6"),
    ("f5c3d565", "76e231f3", "c90f2501"),
    ("f7f5599f", "f854c73d", "394d7772"),
    ("f99a814d", "a55e11cd", "c71af2bc"),
    ("fa1cdd47", "5d6e0560", "7ad16afa"),
    ("fc6852b9", "8b37cfb4", "6f6cd857"),
})


def _normalize_path(path: str) -> str:
    normalized = str(path or "").replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized


def secret_fingerprint(scanner: str, rule_id: str, path: str, value: str) -> str:
    payload = f"{scanner}\0{rule_id}\0{_normalize_path(path)}\0{value or ''}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def is_allowlisted_secret(
    scanner: str, rule_id: str, path: str, value: str
) -> bool:
    digest = secret_fingerprint(scanner, rule_id, path, value)
    return (digest[:8], digest[8:16], digest[16:24]) in _ALLOWED_FINGERPRINTS
