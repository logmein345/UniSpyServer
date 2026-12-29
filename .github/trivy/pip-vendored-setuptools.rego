# Reviewed against pip 26.3.1 and CVE-2025-47273 on 2026-12-29.
# https://github.com/pypa/pip/issues/14318
# https://github.com/advisories/GHSA-5rjg-fvgr-3xxf
# pip vendors only pkg_resources from setuptools 70.3.0, not PackageIndex.
# Do not skip the SBOM or exempt a real installed package by version alone.
package trivy

default ignore = false

ignore if {
    input.VulnerabilityID == "CVE-2025-47273"
    input.PkgName == "setuptools"
    input.InstalledVersion == "70.3.0"
    input.PkgIdentifier.BOMRef == "pkg:pypi/setuptools@70.3.0"
    object.get(input, "PkgPath", "") == ""
}
