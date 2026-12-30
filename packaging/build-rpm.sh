#!/bin/sh
# Builds dist/linhimic-<version>-1.<arch>.rpm. Needs gcc, make and rpm-build.
set -e
cd "$(dirname "$0")/.."
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' app/linhimic/__init__.py)
TOP=$(mktemp -d)
trap 'rm -rf "$TOP"' EXIT
mkdir -p "$TOP/SOURCES" "$TOP/linhimic-$VERSION" dist
cp -r Makefile LICENSE README.md src app data packaging "$TOP/linhimic-$VERSION/"
tar -C "$TOP" -czf "$TOP/SOURCES/linhimic-$VERSION.tar.gz" "linhimic-$VERSION"
rpmbuild -bb --define "_topdir $TOP" --define "ver $VERSION" packaging/linhimic.spec
cp "$TOP"/RPMS/*/*.rpm dist/
