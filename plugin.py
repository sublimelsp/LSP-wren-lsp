"""
LSP client registration for Wren Language Server.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import sublime
import sublime_plugin
from LSP.plugin import ClientConfig, LspPlugin, OnPreStartContext
from lsp_utils import (
    InstallDirectory,
    PlatformAssets,
    download_and_extract_github_asset,
    fetch_latest_github_release_tag,
    select_platform_asset,
)

REPO = "jossephus/wren-lsp"
ASSETS: PlatformAssets = {
    "linux-arm64": "wren-lsp-linux-aarch64",
    "linux-x64": "wren-lsp-linux-x86_64",
    "osx-arm64": "wren-lsp-macos-aarch64",
    "osx-x64": "wren-lsp-macos-x86_64",
    "windows-arm64": "wren-lsp-windows-aarch64.exe",
    "windows-x64": "wren-lsp-windows-x86_64.exe",
}


def get_binary_name() -> str:
    return "wren-lsp.exe" if sublime.platform() == "windows" else "wren-lsp"


def fetch_latest_release_tag() -> str:
    return fetch_latest_github_release_tag(REPO)


class WrenLsp(LspPlugin):

    @classmethod
    def on_pre_start_async(cls, context: OnPreStartContext) -> None:
        if cls.needs_update_or_installation(context.configuration):
            # Keep the version that a previous release of this package downloaded.
            cls.install_or_update(cls.installed_version() if cls.legacy_binary_path().exists() else None)
        cls.remove_legacy_installation()
        context.variables["binary_path"] = cls.binary_path()

    @classmethod
    def storage_path(cls) -> Path:
        return cls.plugin_storage_path

    @classmethod
    def legacy_binary_path(cls) -> Path:
        """The binary that previous releases downloaded directly into the package storage."""
        return cls.storage_path() / get_binary_name()

    @classmethod
    def install_dir(cls, version: str) -> InstallDirectory:
        return InstallDirectory(cls.storage_path(), "server", version, select_platform_asset(ASSETS))

    @classmethod
    def downloaded_binary_path(cls) -> Path | None:
        """The downloaded binary of the installed version, if any. Records that the installation is in use."""
        version = cls.installed_version()
        if not version:
            return None
        install_dir = cls.install_dir(version)
        if not install_dir.is_installed():
            return None
        return install_dir.install(lambda path: cls.download(version, path)) / get_binary_name()

    @classmethod
    def installed_version(cls) -> str | None:
        version_file = cls.storage_path() / "version.txt"
        try:
            if version_file.exists():
                return version_file.read_text().strip() or None
        except Exception as e:
            print(f"WrenLSP: failed reading version.txt: {e}")
        return None

    @classmethod
    def save_installed_version(cls, version: str) -> None:
        version_file = cls.storage_path() / "version.txt"
        version_file.parent.mkdir(parents=True, exist_ok=True)
        version_file.write_text(version)

    @classmethod
    def needs_update_or_installation(cls, configuration: ClientConfig) -> bool:
        if cls.downloaded_binary_path():
            return False
        if cls.legacy_binary_path().exists():
            return True  # Download it again into a directory per version.
        if shutil.which("wren-lsp"):
            return False
        return bool(configuration.settings.get("auto_download", True))

    @classmethod
    def install_or_update(cls, version: str | None = None) -> None:
        """Install the given version, or the latest one, and record it as the installed version."""
        if not version or version == "unknown":
            version = fetch_latest_release_tag()
        cls.install_dir(version).install(lambda path: cls.download(version, path))
        cls.save_installed_version(version)

    @classmethod
    def download(cls, version: str, path: Path) -> None:
        binary_name = get_binary_name()
        download_and_extract_github_asset(
            REPO, version, select_platform_asset(ASSETS), path, filename=binary_name, executables=[binary_name]
        )

    @classmethod
    def remove_legacy_installation(cls) -> None:
        try:
            cls.legacy_binary_path().unlink()
        except OSError:
            pass  # Already removed, or still in use (on Windows) and retried on the next start.

    @classmethod
    def binary_path(cls) -> str:
        binary_path = cls.downloaded_binary_path()
        if binary_path:
            return str(binary_path)
        wren_lsp_in_path = shutil.which("wren-lsp")
        if wren_lsp_in_path:
            return wren_lsp_in_path
        return get_binary_name()


class WrenLspUpdateCommand(sublime_plugin.ApplicationCommand):

    def run(self) -> None:
        sublime.set_timeout_async(self._update, 0)

    def _update(self) -> None:
        try:
            sublime.status_message("WrenLSP: Checking for updates...")
            installed = WrenLsp.installed_version()
            latest = fetch_latest_release_tag()

            if installed == latest and WrenLsp.downloaded_binary_path():
                sublime.message_dialog(f"WrenLSP: Already up to date ({latest})")
                return

            WrenLsp.install_or_update(latest)
            msg = f"WrenLSP: Updated from {installed or 'unknown'} to {latest}. Restart LSP to apply."
            sublime.message_dialog(msg)
        except Exception as e:
            sublime.error_message(f"WrenLSP: Failed to update: {e}")


def plugin_loaded() -> None:
    WrenLsp.register()


def plugin_unloaded() -> None:
    WrenLsp.unregister()
