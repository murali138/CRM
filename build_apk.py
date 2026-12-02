"""
Automated Android APK Builder for SquareFeet CRM.
Uses the installed Android SDK build-tools (aapt2, d8, zipalign, apksigner)
and Android Studio JBR (javac, keytool) to build a signed, installable APK.
"""
import os
import sys
import shutil
import subprocess
import zipfile

# Set UTF-8 encoding for Windows console
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

SDK_ROOT = r"C:\Users\muralitharan\AppData\Local\Android\Sdk"
BUILD_TOOLS = os.path.join(SDK_ROOT, "build-tools", "36.0.0")
PLATFORM_JAR = os.path.join(SDK_ROOT, "platforms", "android-35", "android.jar")
JAVA_HOME = r"C:\Program Files\Android\Android Studio\jbr"
JAVAC = os.path.join(JAVA_HOME, "bin", "javac.exe")
KEYTOOL = os.path.join(JAVA_HOME, "bin", "keytool.exe")

AAPT2 = os.path.join(BUILD_TOOLS, "aapt2.exe")
D8 = os.path.join(BUILD_TOOLS, "d8.bat")
ZIPALIGN = os.path.join(BUILD_TOOLS, "zipalign.exe")
APKSIGNER = os.path.join(BUILD_TOOLS, "apksigner.bat")

ROOT_DIR = os.path.abspath(os.path.dirname(__file__))
BUILD_DIR = os.path.join(ROOT_DIR, "apk_build")
STATIC_DIR = os.path.join(ROOT_DIR, "crm_app", "static")
OUTPUT_APK = os.path.join(ROOT_DIR, "squarefeet-crm.apk")
STATIC_APK = os.path.join(STATIC_DIR, "squarefeet-crm.apk")
LEGACY_OUTPUT_APK = os.path.join(ROOT_DIR, "telecall-crm.apk")
LEGACY_STATIC_APK = os.path.join(STATIC_DIR, "telecall-crm.apk")

BUILD_ENV = os.environ.copy()
BUILD_ENV["JAVA_HOME"] = JAVA_HOME
BUILD_ENV["PATH"] = os.path.join(JAVA_HOME, "bin") + os.pathsep + BUILD_ENV.get("PATH", "")

def run_cmd(cmd, cwd=None, env=None):
    if env is None:
        env = BUILD_ENV
    print(f"[*] Running: {cmd if isinstance(cmd, str) else ' '.join(cmd)}")
    p = subprocess.run(cmd, cwd=cwd, env=env, shell=True, capture_output=True, text=True)
    if p.returncode != 0:
        print(f"[!] Error (exit {p.returncode}):")
        if p.stdout: print("STDOUT:", p.stdout)
        if p.stderr: print("STDERR:", p.stderr)
        raise RuntimeError(f"Command failed: {cmd}")
    return p.stdout

def prepare_directories():
    if os.path.exists(BUILD_DIR):
        shutil.rmtree(BUILD_DIR)
    os.makedirs(os.path.join(BUILD_DIR, "res", "values"), exist_ok=True)
    os.makedirs(os.path.join(BUILD_DIR, "res", "drawable"), exist_ok=True)
    os.makedirs(os.path.join(BUILD_DIR, "src", "com", "squarefeet", "crm"), exist_ok=True)
    os.makedirs(os.path.join(BUILD_DIR, "assets", "www"), exist_ok=True)
    os.makedirs(os.path.join(BUILD_DIR, "bin"), exist_ok=True)

def copy_assets():
    print("[*] Copying web portal assets to assets/www...")
    for item in os.listdir(STATIC_DIR):
        s = os.path.join(STATIC_DIR, item)
        d = os.path.join(BUILD_DIR, "assets", "www", item)
        if os.path.isdir(s):
            shutil.copytree(s, d)
        elif item not in ("telecall-crm.apk", "squarefeet-crm.apk"):
            shutil.copy2(s, d)

def create_manifest():
    manifest_content = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="com.squarefeet.crm"
    android:versionCode="5"
    android:versionName="2.2">

    <uses-sdk android:minSdkVersion="24" android:targetSdkVersion="35" />

    <uses-permission android:name="android.permission.INTERNET" />
    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />
    <uses-permission android:name="android.permission.CALL_PHONE" />

    <!-- Universal Android Screen Support: All sizes, densities and foldables -->
    <supports-screens
        android:smallScreens="true"
        android:normalScreens="true"
        android:largeScreens="true"
        android:xlargeScreens="true"
        android:anyDensity="true"
        android:resizeable="true" />

    <application
        android:label="@string/app_name"
        android:icon="@drawable/ic_launcher"
        android:usesCleartextTraffic="true"
        android:supportsRtl="true"
        android:hardwareAccelerated="true"
        android:theme="@android:style/Theme.DeviceDefault.NoActionBar">
        <activity
            android:name=".MainActivity"
            android:exported="true"
            android:configChanges="orientation|keyboardHidden|screenSize|screenLayout|smallestScreenSize"
            android:windowSoftInputMode="adjustResize">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
"""
    with open(os.path.join(BUILD_DIR, "AndroidManifest.xml"), "w", encoding="utf-8") as f:
        f.write(manifest_content)

def create_resources():
    strings_xml = """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <string name="app_name">SquareFeet CRM</string>
</resources>
"""
    with open(os.path.join(BUILD_DIR, "res", "values", "strings.xml"), "w", encoding="utf-8") as f:
        f.write(strings_xml)

    # Real estate property / square feet launcher icon
    icon_xml = """<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="108dp"
    android:height="108dp"
    android:viewportWidth="108"
    android:viewportHeight="108">
    <path
        android:fillColor="#0D9488"
        android:pathData="M0,0h108v108h-108z"/>
    <!-- Building base -->
    <path
        android:fillColor="#FFFFFF"
        android:pathData="M28,26h52c2.2,0 4,1.8 4,4v56c0,2.2 -1.8,4 -4,4H28c-2.2,0 -4,-1.8 -4,-4V30c0,-2.2 1.8,-4 4,-4z"/>
    <!-- Windows grid representing Square Feet units -->
    <path
        android:fillColor="#0D9488"
        android:pathData="M34,36h16v12h-16z M58,36h16v12h-16z M34,54h16v12h-16z M58,54h16v12h-16z M46,72h16v18h-16z"/>
    <!-- Roof peak accent -->
    <path
        android:fillColor="#34D399"
        android:pathData="M54,14L86,28H22z"/>
</vector>
"""
    with open(os.path.join(BUILD_DIR, "res", "drawable", "ic_launcher.xml"), "w", encoding="utf-8") as f:
        f.write(icon_xml)

def create_java_source():
    java_code = """package com.squarefeet.crm;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.net.Uri;
import android.net.http.SslError;
import android.os.Bundle;
import android.view.KeyEvent;
import android.view.View;
import android.webkit.JavascriptInterface;
import android.webkit.SslErrorHandler;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ProgressBar;
import android.widget.Toast;

public class MainActivity extends Activity {
    private WebView webView;
    private ProgressBar progressBar;
    private SharedPreferences prefs;
    private static final String PREF_SERVER_URL = "server_url";
    private static final String DEFAULT_SERVER_URL = "https://squarefeet-crm.onrender.com";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        // Ensure status bar does not cover or overlap web content
        if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.LOLLIPOP) {
            getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_DRAWS_SYSTEM_BAR_BACKGROUNDS);
            getWindow().clearFlags(android.view.WindowManager.LayoutParams.FLAG_TRANSLUCENT_STATUS);
            getWindow().setStatusBarColor(android.graphics.Color.parseColor("#0a0d14"));
        }

        prefs = getSharedPreferences("squarefeet_prefs", Context.MODE_PRIVATE);
        String currentUrl = prefs.getString(PREF_SERVER_URL, "");
        if (currentUrl.isEmpty() 
            || currentUrl.contains("192.168.1.11") 
            || currentUrl.contains("10.44.134.189") 
            || currentUrl.contains("lhr.life")
            || currentUrl.contains("localhost")) {
            prefs.edit().putString(PREF_SERVER_URL, DEFAULT_SERVER_URL).apply();
        }

        FrameLayout rootLayout = new FrameLayout(this);
        rootLayout.setFitsSystemWindows(true);
        rootLayout.setBackgroundColor(android.graphics.Color.parseColor("#0a0d14"));

        webView = new WebView(this);
        progressBar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progressBar.setMax(100);
        progressBar.setVisibility(View.GONE);

        FrameLayout.LayoutParams pbParams = new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, 8
        );
        rootLayout.addView(webView);
        rootLayout.addView(progressBar, pbParams);

        setContentView(rootLayout);

        setupWebView();
        loadCRMApp();
    }

    private void setupWebView() {
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setAllowFileAccess(true);
        settings.setAllowContentAccess(true);
        settings.setAllowUniversalAccessFromFileURLs(true);
        settings.setAllowFileAccessFromFileURLs(true);

        // Mobile responsive viewport settings: match device CSS pixel ratio 1:1
        settings.setUseWideViewPort(true);
        settings.setLoadWithOverviewMode(false);
        settings.setSupportZoom(false);
        settings.setBuiltInZoomControls(false);
        settings.setDisplayZoomControls(false);
        settings.setTextZoom(100);
        settings.setCacheMode(WebSettings.LOAD_DEFAULT);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);

        webView.setLayerType(View.LAYER_TYPE_HARDWARE, null);
        webView.setScrollBarStyle(View.SCROLLBARS_INSIDE_OVERLAY);
        webView.addJavascriptInterface(new WebAppInterface(this), "AndroidApp");

        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onProgressChanged(WebView view, int newProgress) {
                if (newProgress < 100) {
                    progressBar.setVisibility(View.VISIBLE);
                    progressBar.setProgress(newProgress);
                } else {
                    progressBar.setVisibility(View.GONE);
                }
            }
        });

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                String url = request.getUrl().toString();
                return handleUrl(url);
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, String url) {
                return handleUrl(url);
            }

            private boolean handleUrl(String url) {
                if (url.startsWith("tel:")) {
                    Intent intent = new Intent(Intent.ACTION_DIAL, Uri.parse(url));
                    startActivity(intent);
                    return true;
                }
                if (url.startsWith("mailto:")) {
                    Intent intent = new Intent(Intent.ACTION_SENDTO, Uri.parse(url));
                    startActivity(intent);
                    return true;
                }
                return false;
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request != null && request.isForMainFrame()) {
                    String url = request.getUrl().toString();
                    if (url.startsWith("http")) {
                        Toast.makeText(MainActivity.this, "Connecting to local offline bundle...", Toast.LENGTH_SHORT).show();
                        view.loadUrl("file:///android_asset/www/index.html");
                    }
                }
            }

            @Override
            public void onReceivedError(WebView view, int errorCode, String description, String failingUrl) {
                if (failingUrl != null && failingUrl.startsWith("http")) {
                    Toast.makeText(MainActivity.this, "Connecting to local offline bundle...", Toast.LENGTH_SHORT).show();
                    view.loadUrl("file:///android_asset/www/index.html");
                }
            }

            @Override
            public void onReceivedSslError(WebView view, SslErrorHandler handler, SslError error) {
                handler.proceed();
            }
        });
    }

    private void loadCRMApp() {
        String serverUrl = prefs.getString(PREF_SERVER_URL, DEFAULT_SERVER_URL);
        webView.loadUrl(serverUrl);
    }

    public void showServerUrlDialog() {
        AlertDialog.Builder builder = new AlertDialog.Builder(this);
        builder.setTitle("Select CRM Server");
        String[] options = new String[] {
            "Render Cloud (squarefeet-crm.onrender.com)",
            "Hostinger VPS / Domain (Custom)",
            "Local Wi-Fi (10.44.134.189)",
            "Enter Custom URL",
            "Load Offline Local Bundle"
        };
        builder.setItems(options, (dialog, which) -> {
            if (which == 0) {
                switchServer("https://squarefeet-crm.onrender.com");
            } else if (which == 1 || which == 3) {
                promptCustomServerUrl();
            } else if (which == 2) {
                switchServer("http://10.44.134.189:8050");
            } else if (which == 4) {
                webView.loadUrl("file:///android_asset/www/index.html");
            }
        });
        builder.setNegativeButton("Cancel", null);
        builder.show();
    }

    private void promptCustomServerUrl() {
        AlertDialog.Builder builder = new AlertDialog.Builder(this);
        builder.setTitle("Hostinger / Custom Server URL");
        final EditText input = new EditText(this);
        input.setHint("e.g. https://crm.yourdomain.com or IP:8050");
        input.setText(prefs.getString(PREF_SERVER_URL, DEFAULT_SERVER_URL));
        builder.setView(input);
        builder.setPositiveButton("Connect", (dialog, which) -> {
            String newUrl = input.getText().toString().trim();
            if (!newUrl.isEmpty()) {
                if (!newUrl.startsWith("http://") && !newUrl.startsWith("https://")) {
                    newUrl = "http://" + newUrl;
                }
                switchServer(newUrl);
            }
        });
        builder.setNegativeButton("Cancel", null);
        builder.show();
    }

    private void switchServer(String newUrl) {
        prefs.edit().putString(PREF_SERVER_URL, newUrl).apply();
        webView.loadUrl(newUrl);
        Toast.makeText(this, "Connecting to: " + newUrl, Toast.LENGTH_SHORT).show();
    }

    @Override
    public boolean onKeyDown(int keyCode, KeyEvent event) {
        if (keyCode == KeyEvent.KEYCODE_BACK) {
            // Check if web app handles the back event (e.g. dismissing open modals / bottom sheets)
            webView.evaluateJavascript(
                "(function() { return window.handleAndroidBack ? window.handleAndroidBack() : false; })();",
                new ValueCallback<String>() {
                    @Override
                    public void onReceiveValue(String value) {
                        if (!"true".equalsIgnoreCase(value)) {
                            if (webView.canGoBack()) {
                                webView.goBack();
                            } else {
                                moveTaskToBack(true);
                            }
                        }
                    }
                }
            );
            return true;
        }
        return super.onKeyDown(keyCode, event);
    }

    public class WebAppInterface {
        Context mContext;

        WebAppInterface(Context c) {
            mContext = c;
        }

        @JavascriptInterface
        public void openServerSettings() {
            runOnUiThread(() -> showServerUrlDialog());
        }

        @JavascriptInterface
        public String getServerUrl() {
            return prefs.getString(PREF_SERVER_URL, DEFAULT_SERVER_URL);
        }

        @JavascriptInterface
        public void setServerUrl(String url) {
            if (url != null && !url.trim().isEmpty()) {
                String clean = url.trim();
                if (!clean.startsWith("http://") && !clean.startsWith("https://")) {
                    clean = "http://" + clean;
                }
                prefs.edit().putString(PREF_SERVER_URL, clean).apply();
            }
        }

        @JavascriptInterface
        public String executeHttp(String urlStr, String method, String body, String token) {
            try {
                java.net.URL url = new java.net.URL(urlStr);
                java.net.HttpURLConnection conn = (java.net.HttpURLConnection) url.openConnection();
                conn.setRequestMethod(method != null ? method.toUpperCase() : "GET");
                conn.setConnectTimeout(30000);
                conn.setReadTimeout(45000);
                conn.setRequestProperty("Content-Type", "application/json");
                conn.setRequestProperty("Accept", "application/json");
                if (token != null && !token.isEmpty()) {
                    conn.setRequestProperty("Authorization", "Bearer " + token);
                }
                if (("POST".equalsIgnoreCase(method) || "PUT".equalsIgnoreCase(method)) && body != null && !body.isEmpty()) {
                    conn.setDoOutput(true);
                    try (java.io.OutputStream os = conn.getOutputStream()) {
                        os.write(body.getBytes(java.nio.charset.StandardCharsets.UTF_8));
                    }
                }
                int code = conn.getResponseCode();
                java.io.InputStream is = (code >= 200 && code < 400) ? conn.getInputStream() : conn.getErrorStream();
                StringBuilder sb = new StringBuilder();
                if (is != null) {
                    try (java.io.BufferedReader br = new java.io.BufferedReader(new java.io.InputStreamReader(is, java.nio.charset.StandardCharsets.UTF_8))) {
                        String line;
                        while ((line = br.readLine()) != null) {
                            sb.append(line);
                        }
                    }
                }
                String resp = sb.toString().trim();
                if (!resp.startsWith("{") && !resp.startsWith("[")) {
                    resp = "{\\\"message\\\":\\\"" + resp.replace((char) 34, (char) 39) + "\\\"}";
                }
                return "{\\\"statusCode\\\":" + code + ",\\\"data\\\":" + resp + "}";
            } catch (Exception e) {
                return "{\\\"statusCode\\\":0,\\\"error\\\":\\\"" + e.getClass().getSimpleName() + ": " + (e.getMessage() != null ? e.getMessage().replace((char) 34, (char) 39) : "network error") + "\\\"}";
            }
        }

        @JavascriptInterface
        public void dialNumber(String phoneNumber) {
            Intent intent = new Intent(Intent.ACTION_DIAL, Uri.parse("tel:" + phoneNumber));
            mContext.startActivity(intent);
        }

        @JavascriptInterface
        public void showToast(String message) {
            Toast.makeText(mContext, message, Toast.LENGTH_SHORT).show();
        }
    }
}
"""
    java_file = os.path.join(BUILD_DIR, "src", "com", "squarefeet", "crm", "MainActivity.java")
    with open(java_file, "w", encoding="utf-8") as f:
        f.write(java_code)

def build_apk():
    print("[1/7] Preparing build workspace...")
    prepare_directories()
    copy_assets()
    create_manifest()
    create_resources()
    create_java_source()

    # Step 2: Compile resources with aapt2
    print("[2/7] Compiling Android resources (aapt2)...")
    res_zip = os.path.join(BUILD_DIR, "compiled_res.zip")
    run_cmd(f'"{AAPT2}" compile --dir "{os.path.join(BUILD_DIR, "res")}" -o "{res_zip}"')

    # Step 3: Link resources into unaligned APK
    print("[3/7] Linking package and assets (aapt2 link)...")
    manifest = os.path.join(BUILD_DIR, "AndroidManifest.xml")
    assets_dir = os.path.join(BUILD_DIR, "assets")
    unaligned_apk = os.path.join(BUILD_DIR, "unaligned.apk")
    gen_dir = os.path.join(BUILD_DIR, "gen")
    os.makedirs(gen_dir, exist_ok=True)

    run_cmd(
        f'"{AAPT2}" link -I "{PLATFORM_JAR}" '
        f'--manifest "{manifest}" '
        f'-o "{unaligned_apk}" '
        f'-A "{assets_dir}" '
        f'--java "{gen_dir}" '
        f'--auto-add-overlay '
        f'"{res_zip}"'
    )

    # Step 4: Compile Java sources
    print("[4/7] Compiling Java code (javac)...")
    src_dir = os.path.join(BUILD_DIR, "src")
    bin_dir = os.path.join(BUILD_DIR, "bin")
    
    # Collect all java files
    java_files = []
    for root, _, files in os.walk(src_dir):
        for file in files:
            if file.endswith(".java"):
                java_files.append(os.path.join(root, file))
    for root, _, files in os.walk(gen_dir):
        for file in files:
            if file.endswith(".java"):
                java_files.append(os.path.join(root, file))

    files_list = os.path.join(BUILD_DIR, "sources.txt")
    with open(files_list, "w", encoding="utf-8") as f:
        for jf in java_files:
            f.write(f'"{jf.replace(os.sep, "/")}"\n')

    run_cmd(f'"{JAVAC}" -source 17 -target 17 -cp "{PLATFORM_JAR}" -d "{bin_dir}" @sources.txt', cwd=BUILD_DIR)

    # Step 5: Convert class files to Dalvik DEX (d8)
    print("[5/7] Converting to Dalvik DEX (d8)...")
    dex_dir = os.path.join(BUILD_DIR, "dex")
    os.makedirs(dex_dir, exist_ok=True)
    jar_exe = os.path.join(JAVA_HOME, "bin", "jar.exe")
    classes_jar = os.path.join(BUILD_DIR, "classes.jar")

    run_cmd(f'"{jar_exe}" cf "{classes_jar}" -C "{bin_dir}" .', cwd=BUILD_DIR)
    run_cmd(f'"{D8}" --min-api 24 --output "{dex_dir}" --lib "{PLATFORM_JAR}" "{classes_jar}"', cwd=BUILD_DIR)

    # Step 6: Add classes.dex into unaligned APK
    print("[6/7] Adding classes.dex to APK...")
    dex_file = os.path.join(dex_dir, "classes.dex")
    with zipfile.ZipFile(unaligned_apk, 'a') as apk:
        apk.write(dex_file, "classes.dex")

    # Step 7: Zipalign & Sign
    print("[7/7] Aligning and signing APK (zipalign & apksigner)...")
    aligned_apk = os.path.join(BUILD_DIR, "aligned.apk")
    if os.path.exists(aligned_apk):
        os.remove(aligned_apk)
    run_cmd(f'"{ZIPALIGN}" -v -p 4 "{unaligned_apk}" "{aligned_apk}"')

    # Generate debug keystore if not exists
    keystore = os.path.join(ROOT_DIR, "debug.keystore")
    if not os.path.exists(keystore):
        print("[*] Generating debug signing keystore...")
        run_cmd(
            f'"{KEYTOOL}" -genkey -v -keystore "{keystore}" -alias androiddebugkey '
            f'-keyalg RSA -keysize 2048 -validity 10000 -storepass android -keypass android '
            f'-dname "CN=Android Debug,O=Android,C=US"'
        )

    # Sign APK
    run_cmd(
        f'"{APKSIGNER}" sign --ks "{keystore}" --ks-pass pass:android '
        f'--key-pass pass:android --ks-key-alias androiddebugkey '
        f'--out "{OUTPUT_APK}" "{aligned_apk}"'
    )

    # Copy to static web folder and legacy alias for 1-click in-browser download
    shutil.copy2(OUTPUT_APK, STATIC_APK)
    shutil.copy2(OUTPUT_APK, LEGACY_OUTPUT_APK)
    shutil.copy2(OUTPUT_APK, LEGACY_STATIC_APK)
    
    apk_size = os.path.getsize(OUTPUT_APK) / 1024
    print("=" * 64)
    print(f" SUCCESS! SquareFeet CRM Android APK generated successfully!")
    print(f" Output Location   : {OUTPUT_APK}")
    print(f" Web Download URL  : http://localhost:8050/squarefeet-crm.apk")
    print(f" Mobile Wi-Fi URL  : http://10.44.134.189:8050/squarefeet-crm.apk")
    print(f" Legacy Alias URL  : http://localhost:8050/telecall-crm.apk")
    print(f" Package File Size : {apk_size:.1f} KB")
    print("=" * 64)

if __name__ == "__main__":
    build_apk()
