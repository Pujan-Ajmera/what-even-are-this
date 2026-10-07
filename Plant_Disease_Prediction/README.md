# 🌿 Plant Doctor - Flutter Mobile App & Express Backend

An AI-powered agricultural diagnosis mobile app built with **Flutter (Material 3)** for Android & iOS, connected to an **Express + Google Gemini Flash** backend. It detects plant diseases, nutrient deficiencies, and pest infestations, delivering step-by-step treatment plans, chemical active ingredients, and traditional Indian desi remedies in **English**, **Hindi (हिन्दी)**, and **Gujarati (ગુજરાતી)**.

---

## 📱 Features

- **Material 3 Design**: Emerald green theme (`#2E7D32`), light/dark mode support, rounded cards (16px), and Nunito typography with Indian language support.
- **Camera & Gallery**: Photo capture (`image_picker`) with image resizing (max 1280px, ~80% quality) and client-side format/size validation (JPG/PNG/WEBP, max 5 MB).
- **Strict Non-Plant Filter**: Gemini rejects images containing people, faces, animals, screenshots, documents, or inanimate objects (`is_plant: false`). Displays a dedicated **"Not a Plant Image"** screen with a "Try Again" action.
- **Structured Diagnosis Report**:
  - Image thumbnail, plant name, scientific name, and condition name.
  - Confidence chip (**High** - green, **Medium** - orange, **Low** - red) and Health badge (**Healthy Plant** vs **Condition Detected**).
  - Expandable Material 3 cards: Description, Symptoms, Causes, How to Treat, Medical Solutions (chemical active ingredients), Desi Remedies (Indian recipes), Recovery Tips, Prevention Tips, and When to See an Expert.
  - Uncertainty / daylight retake guidance if confidence is low.
- **Multilingual Support & Caching**: Supports English, Hindi, and Gujarati. Switching languages on the result screen dynamically re-fetches or serves from an in-memory cache without re-uploading the image.
- **Resilient Networking**: 30-second timeout, offline handling (`SocketException`), rate limit detection (429), and automatic retry on invalid JSON.

---

## 📁 Project Structure

```
Plant_Disease_Prediction/
├── lib/
│   ├── main.dart                      # App entry point, Material 3 theme & GoogleFonts
│   ├── config.dart                    # API base URL & runtime configuration
│   ├── models/
│   │   └── analysis_result.dart       # Null-safe model with fromJson/toJson
│   ├── services/
│   │   └── api_service.dart           # HTTP client, 30s timeout, 429 & retry logic
│   ├── providers/
│   │   └── app_provider.dart          # State management, image picking, language cache
│   ├── l10n/
│   │   └── app_strings.dart           # Complete localization (EN, HI, GU)
│   ├── screens/
│   │   ├── home_screen.dart           # Primary photo cards, tips & language picker
│   │   ├── preview_screen.dart        # Image preview & analyze action
│   │   ├── result_screen.dart         # Full diagnostic report with shimmer loader
│   │   └── not_plant_screen.dart      # Rejection UI for non-plant images
│   └── widgets/
│       ├── section_card.dart          # Expandable card with bullet/numbered lists
│       ├── confidence_chip.dart       # High/Medium/Low confidence chip
│       └── language_selector.dart     # Segmented and popup language selector
│
├── android/
│   └── app/
│       ├── build.gradle               # minSdk 21, compileSdk 34
│       └── src/main/AndroidManifest.xml # CAMERA, INTERNET, usesCleartextTraffic
│
├── ios/
│   └── Runner/Info.plist              # NSCameraUsageDescription, NSPhotoLibraryUsageDescription
│
├── pubspec.yaml                       # Flutter dependencies
│
└── server/                            # Node.js + Express Backend
    ├── index.js                       # POST /api/analyze with Gemini Flash & schema
    ├── package.json
    ├── .env                           # GEMINI_API_KEY
    └── .env.example
```

---

## 🛠️ Step-by-Step Setup & Execution

### Step 1: Start the Backend Server

1. Navigate to the `server/` directory:
   ```bash
   cd server
   ```
2. Verify `server/.env` contains your Gemini API key:
   ```env
   PORT=5000
   GEMINI_API_KEY=your_gemini_api_key_here
   ```
3. Start the server:
   ```bash
   npm run dev
   ```
   The backend will start on **`http://localhost:5000`**.

---

### Step 2: Run the Flutter App

1. Install Flutter dependencies:
   ```bash
   flutter pub get
   ```

2. **Run on Android Emulator**:
   The Android emulator accesses your computer's localhost via `http://10.0.2.2:5000`:
   ```bash
   flutter run --dart-define=API_BASE_URL=http://10.0.2.2:5000
   ```

3. **Run on Physical Android Device**:
   Find your computer's local Wi-Fi IP address (e.g. `192.168.1.100` via `ipconfig` or `ifconfig`) and ensure both your phone and PC are on the same Wi-Fi network:
   ```bash
   flutter run --dart-define=API_BASE_URL=http://192.168.1.100:5000
   ```

4. **Run on iOS Simulator**:
   ```bash
   flutter run --dart-define=API_BASE_URL=http://localhost:5000
   ```

---

### Step 3: Build Release APK

To generate a standalone Android APK:
```bash
flutter build apk --release --dart-define=API_BASE_URL=https://your-production-server.com
```
The output file will be located at:
`build/app/outputs/flutter-apk/app-release.apk`

---

## 🌐 Deploying the Backend (Free Tier)

### Deploy to Render
1. Create a free account at [render.com](https://render.com).
2. Click **New Web Service** and link your repository.
3. Configure:
   - **Root Directory**: `server`
   - **Build Command**: `npm install`
   - **Start Command**: `node index.js`
4. Add Environment Variable:
   - `GEMINI_API_KEY`: `your_gemini_api_key`
5. Copy your Render service URL (e.g., `https://plant-doctor-api.onrender.com`) and run the app with:
   ```bash
   flutter run --dart-define=API_BASE_URL=https://plant-doctor-api.onrender.com
   ```
