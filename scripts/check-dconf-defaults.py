#!/usr/bin/env python3
"""Validate staged defaults against compiled target schemas; never writes host settings."""
import configparser
import os
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from gi.repository import Gio, GLib

root = Path(__file__).resolve().parents[1]  # repository root
includes = root / 'config/includes.chroot'
assert (includes / 'etc/dconf/profile/user').read_text().splitlines() == ['user-db:user', 'system-db:local']
extension = includes / 'usr/share/gnome-shell/extensions/nexshell@nexos'
metadata = json.loads((extension / 'metadata.json').read_text())
assert metadata['uuid'] == 'nexshell@nexos' and metadata['shell-version'] == ['48']
assert metadata['settings-schema'] == 'org.gnome.shell.extensions.nexshell'
for wallpaper in ['default.svg', 'dark.svg']:
    assert (includes / 'usr/share/backgrounds/nexos' / wallpaper).is_file()
source = Gio.SettingsSchemaSource.new_from_directory(sys.argv[1], None, False)
with tempfile.TemporaryDirectory(prefix='nexgnome-check-') as directory:
    temp = Path(directory)
    database = temp / 'defaults'
    subprocess.run(['dconf', 'compile', str(database),
                    str(includes / 'etc/dconf/db/local.d')], check=True)
    profile = temp / 'profile'
    profile.write_text(f'user-db:user\nfile-db:{database}\n')
    env = dict(os.environ, DCONF_PROFILE=str(profile), XDG_CONFIG_HOME=str(temp / 'config'),
               GSETTINGS_SCHEMA_DIR=sys.argv[1], GSETTINGS_BACKEND='dconf')
    count = 0
    files = sorted((includes / 'etc/dconf/db/local.d').iterdir())
    # Later files override earlier ones (03-nexos-live overrides favorites in
    # the live image and is deleted on install); only the last value of a key
    # is expected to be inherited.
    last = {}
    for path in files:
        config = configparser.ConfigParser(interpolation=None)
        config.read(path)
        for section in config.sections():
            for key in config[section]:
                last[(section, key)] = path
    for path in files:
        config = configparser.ConfigParser(interpolation=None)
        config.read(path)
        for section in config.sections():
            schema_id = section.replace('/', '.')
            schema = source.lookup(schema_id, False)
            assert schema, f'Missing target schema: {schema_id}'
            for key, text in config[section].items():
                assert schema.has_key(key), f'Missing key: {schema_id} {key}'
                definition = schema.get_key(key)
                value = GLib.Variant.parse(definition.get_value_type(), text, None, None)
                assert definition.range_check(value), f'Invalid value: {schema_id} {key}: {text}'
                if last[(section, key)] != path:
                    count += 1
                    continue
                actual = subprocess.check_output(['gsettings', 'get', schema_id, key], env=env, text=True).strip()
                observed = GLib.Variant.parse(definition.get_value_type(), actual, None, None)
                assert observed.equal(value), f'Default not inherited: {schema_id} {key}: {actual}'
                count += 1
    print(f'{count} defaults pass target schema/type/range and fresh-user dconf inheritance checks')
