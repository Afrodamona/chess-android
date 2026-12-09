CHESS - ANDROID (Kivy) PROJECT
==============================
Files: main.py (app), chess_engine.py (rules + computer), DejaVuSans.ttf (font that
contains the chess piece symbols - Android's default font does not),
buildozer.spec (APK settings), .github/workflows/build-apk.yml (cloud build).

1) TRY IT ON YOUR PC FIRST
   pip install kivy
   python main.py

2) BUILD THE APK - easiest: GitHub (no Linux needed)
   a. Create a new GitHub repository and upload everything in this folder
      (keep the .github folder).
   b. Open the repo's "Actions" tab -> "Build APK" -> wait ~15-30 minutes.
      (If it does not start by itself: "Run workflow".)
   c. Open the finished run -> "Artifacts" -> download "chess-apk" -> unzip -> .apk
   d. Copy the .apk to your phone, open it, allow "install unknown apps".

3) BUILD THE APK - on your own computer (Linux, or Windows via WSL2 Ubuntu)
   sudo apt update
   sudo apt install -y git zip unzip openjdk-17-jdk python3-pip autoconf libtool \
        pkg-config zlib1g-dev libncurses-dev cmake libffi-dev libssl-dev
   pip3 install --user --upgrade buildozer cython
   cd chess_android
   buildozer android debug
   -> the APK appears in the bin/ folder. First build downloads a lot (~10-30 min).

Notes
 * The first build is slow; later builds are much faster.
 * "Hard" level may take a few seconds per move on older phones (it runs in the
   background, the screen stays responsive).
 * DejaVu fonts are free to redistribute (see https://dejavu-fonts.github.io/License.html).
 * To change the app name/icon/package id, edit buildozer.spec.
