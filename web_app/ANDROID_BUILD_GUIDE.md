# ANDROID BUILD & RUN GUIDE
## AP Cotton Field Detection (Capacitor Native Android)

**Package ID:** `in.gov.ap.cotton.agrisense`  
**Application Name:** AP Cotton Field Detection  
**Target SDK:** 34 (Android 14) / Min SDK: 22 (Android 5.1)  

---

### Prerequisites
1. **Android Studio** (Hedgehog / Iguana / Jellyfish or later) installed with Android SDK Tools and Platform 34.
2. **Java Development Kit (JDK):** OpenJDK 17 or 21. Set `JAVA_HOME`.
3. **Environment Variables:**
   ```powershell
   $env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
   $env:PATH = "$env:ANDROID_HOME\platform-tools;$env:ANDROID_HOME\cmdline-tools\latest\bin;" + $env:PATH
   ```

---

### Build Instructions

#### Step 1: Build Web Bundle & Sync Native Android
```powershell
cd D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\web_app
npm run build
npx cap sync android
```

#### Step 2: Open in Android Studio
```powershell
npx cap open android
```
Or directly open `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\web_app\android` in Android Studio.

#### Step 3: Command-Line Debug APK Build
```powershell
cd D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\web_app\android
.\gradlew.bat assembleDebug
```
The output APK is generated at:
`android/app/build/outputs/apk/debug/app-debug.apk`

#### Step 4: Run on Connected Physical Device or Emulator
```powershell
adb devices
adb install -r app/build/outputs/apk/debug/app-debug.apk
# Or run live via capacitor:
cd ..
npx cap run android
```

---

### Configured Features
- **App Icons:** 5 standard mipmap densities (`mdpi`, `hdpi`, `xhdpi`, `xxhdpi`, `xxxhdpi`) generated with custom agricultural cotton motif.
- **Splash Screen:** Styled agricultural splash screen in `#2f4b2e` theme.
- **Hardware Back Button:** Native back button handling (navigates between views, then exits gracefully from Explore).
- **Network Awareness:** Detects offline mode and surfaces an alert banner while gracefully serving cached vector features.
- **Configurable Cloud Run API:** Set `VITE_API_BASE_URL` in `.env.production` before running `npm run build`.
