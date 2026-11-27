#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON_VERSION="${PYTHON_VERSION:-3.12}"
VERSION="$(python3 -c "import re; print(re.search(r'__version__ = \"(.+)\"', open('$ROOT/src/tuxmeeter/__init__.py').read()).group(1))")"
BUILD="$ROOT/build/appimage"
APPDIR="$BUILD/TuxMeeter-x86_64"
OUT="$ROOT/dist/TuxMeeter-$VERSION-x86_64.AppImage"
RNNOISE_VERSION="0.4.6"
APPIMAGETOOL_URL="https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"

if ! python3 -c "import python_appimage" 2>/dev/null; then
    python3 -m pip install --user python-appimage
fi

rm -rf "$BUILD"
mkdir -p "$BUILD/recipe" "$BUILD/wheel" "$ROOT/dist"

python3 -m pip wheel --no-deps -w "$BUILD/wheel" "$ROOT"
cp "$ROOT/packaging/appimage/"* "$BUILD/recipe/"
cp "$ROOT/data/tuxmeeter.png" "$BUILD/recipe/"
ls "$BUILD"/wheel/*.whl > "$BUILD/recipe/requirements.txt"

ARGS=(-p "$PYTHON_VERSION" --no-packaging)
if [ -n "${BASE_IMAGE:-}" ]; then
    ARGS+=(-b "$BASE_IMAGE")
fi
(cd "$BUILD" && python3 -m python_appimage build app "${ARGS[@]}" recipe)

SITE="$(echo "$APPDIR"/opt/python*/lib/python*/site-packages)"
PYSIDE="$SITE/PySide6"
QT="$PYSIDE/Qt"

python3 -m pip download --no-deps --only-binary=:all: --platform manylinux1_x86_64 \
    -d "$BUILD/rnnoise" "pyrnnoise==$RNNOISE_VERSION"
mkdir -p "$SITE/tuxmeeter/lib"
python3 -c "import sys, zipfile; z = zipfile.ZipFile(sys.argv[1]); \
name = next(n for n in z.namelist() if n.endswith('/librnnoise.so')); \
open(sys.argv[2], 'wb').write(z.read(name))" "$(ls "$BUILD"/rnnoise/pyrnnoise-*.whl)" "$SITE/tuxmeeter/lib/librnnoise.so"

rm -rf "$SITE"/pip "$SITE"/pip-*.dist-info
rm -rf "$QT/qml" "$QT/metatypes" "$QT/translations" "$QT/libexec"
rm -rf "$PYSIDE/include" "$PYSIDE/typesystems" "$PYSIDE/scripts" "$PYSIDE/glue" "$PYSIDE/doc"
rm -rf "$QT/plugins/designer" "$QT/plugins/qmltooling" "$QT/plugins/sqldrivers" \
       "$QT/plugins/wayland-graphics-integration-server" "$QT/plugins/egldeviceintegrations" \
       "$QT/plugins/printsupport" "$QT/plugins/vectorimageformats"
rm -f "$QT/plugins/platforms/"libqeglfs* "$QT/plugins/platforms/"libqlinuxfb* \
      "$QT/plugins/platforms/"libqvnc* "$QT/plugins/platforms/"libqvkkhrdisplay*
find "$PYSIDE" -maxdepth 1 -type f \( -name "*.pyi" -o \( -perm -u+x ! -name "*.so*" \) \) -delete
for mod in Designer Help Labs Lottie Qml Quick Sql Test UiTools WaylandCompositor WaylandEgl \
           EglFS EglFs PrintSupport Concurrent; do
    rm -f "$QT/lib/libQt6$mod"*
done
for mod in QtDesigner QtHelp QtLabsStyleKit QtQml QtQmlFeatures QtQuick QtQuickControls2 QtQuickTest \
           QtQuickWidgets QtSql QtTest QtUiTools QtPrintSupport QtConcurrent QtOpenGLWidgets QtXml QtSvgWidgets; do
    rm -f "$PYSIDE/$mod".*
done
rm -f "$PYSIDE"/libpyside6qml*
find "$SITE" -type d -name tests -path "*/scipy/*" -prune -exec rm -rf {} +
find "$SITE" -type d -name tests -path "*/numpy/*" -prune -exec rm -rf {} +
find "$APPDIR" -name "__pycache__" -type d -prune -exec rm -rf {} +

ln -sfn tuxmeeter.png "$APPDIR/.DirIcon"
for wrapper in "$APPDIR"/usr/bin/python*; do
    if [ -f "$wrapper" ] && head -c 2 "$wrapper" | grep -q '#!'; then
        sed -i 's|^"\$APPDIR/opt/python|exec "$APPDIR/opt/python|' "$wrapper"
    fi
done

if [ -n "${NO_PACKAGING:-}" ]; then
    echo "AppDir left in $APPDIR"
    exit 0
fi

TOOL="${APPIMAGETOOL:-$BUILD/appimagetool}"
if [ ! -x "$TOOL" ]; then
    curl -fsSL -o "$TOOL" "$APPIMAGETOOL_URL"
    chmod +x "$TOOL"
fi

ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$TOOL" --no-appstream "$APPDIR" "$OUT"
chmod +x "$OUT"
echo "Built $OUT"
