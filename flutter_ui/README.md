# Spectrum Tool Flutter UI

Desktop GUI for the standalone Spectrum Tool Engine. The interface is built around one shared measurement workspace, not separate conversion screens.

## End-user workflow

1. Add files and/or directories once. The same source set is used by every processing stage.
2. The GUI calls the Engine `scan` command and displays discovered `.sp` files and numbered Origin TXT groups.
3. Run `.sp` → TXT conversion when needed. The GUI then rescans the selected locations and the configured output directory, making newly created TXT groups available without asking the user to select them again.
4. Open the OriginLab 2D or OriginLab 3D vertical tab. Each tab explains the resulting table format, lists compatible groups and provides its own processing button. Select the groups to process in that tab. 3D is available only for groups whose filenames have numbered slice suffixes.
5. Run the selected operation. The GUI sends the selected groups to the existing CLI operation; it does not implement scientific parsing, grouping or calculations itself.

The output directory, recursive discovery option and existing-file policy are shared across stages. The activity journal is global, permanently visible below the workspace, uses end-user wording rather than command-line arguments, and remains intact throughout the workflow. Lists show a scrollbar when their contents exceed the visible area.

## GUI scope

Only end-user processing is exposed:

- `.sp` conversion for BL Calculator;
- OriginLab 2D post-processing;
- OriginLab 3D table assembly from numbered TXT slices.

Developer-only tools remain CLI-only. The GUI does not expose `.sp3` inspection or detailed binary-research metadata generation.

## Requirements

- Flutter SDK with Linux, Windows or macOS desktop support enabled.
- Standalone `spectrum-tool` Engine built for the target OS and architecture.

## Run in development

Generate native desktop runners once, from this directory:

```bash
flutter create --platforms=linux,windows,macos .
flutter pub get
```

Then run:

```bash
SPECTRUM_TOOL_ENGINE="$(realpath ../dist/package/spectrum-tool)" flutter run -d linux
```

Use `-d windows` or `-d macos` on the corresponding host platform.

The Engine is resolved in this order:

1. Path selected in **Настройки Engine** (current application session).
2. `SPECTRUM_TOOL_ENGINE` environment variable.
3. `engine/<platform>/<executable>` beside the Flutter executable.
4. macOS bundle resource location `../Resources/engine/macos/<executable>`.
5. Linux package location `../lib/spectrum_tool/engine/linux/<executable>`.

Do not ship the Python source tree or virtual environment to end users. Bundle the target platform's standalone Engine with the Flutter application.

## Build

```bash
flutter build linux --release
flutter build windows --release
flutter build macos --release
```

Build each desktop target on its supported host platform and package the matching standalone Engine.
