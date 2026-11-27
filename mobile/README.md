# DondeCompro — App Móvil Nativa (Android & iOS con Capacitor)

DondeCompro está preparado para empaquetarse como aplicación móvil nativa para **Android (Google Play)** e **iOS (App Store)** mediante **Capacitor**, reutilizando el frontend Next.js 15 y exponiendo acceso nativo a **GPS en tiempo real**, **Cámara para códigos de barras** y **OAuth Google / Apple**.

## Requisitos previos
- Node.js 20+
- **Android**: Android Studio + SDK 34+
- **iOS**: macOS con Xcode 15+ y CocoaPods

## Pasos de compilación nativa

1. Instalar Capacitor y plugins nativos dentro de `frontend/`:
   ```bash
   cd frontend
   npm install @capacitor/core @capacitor/cli @capacitor/android @capacitor/ios @capacitor/geolocation @capacitor/camera @capacitor/status-bar
   ```
2. Configurar la URL de producción de la API en `frontend/.env.production`:
   ```env
   NEXT_PUBLIC_API_URL=https://api.dondecompro.app/api/v1
   ```
3. Generar el build y sincronizar proyectos nativos:
   ```bash
   npm run build
   npx cap add android
   npx cap add ios
   npm run mobile:sync
   ```
4. Abrir en los IDEs nativos para firmar y publicar:
   - Android: `npm run mobile:android` (generar `.aab` firmado para Google Play Console)
   - iOS: `npm run mobile:ios` (archivar `.ipa` en Xcode para App Store Connect)

## Permisos nativos requeridos
- **Android (`AndroidManifest.xml`)**: `ACCESS_FINE_LOCATION`, `ACCESS_COARSE_LOCATION`, `CAMERA`, `INTERNET`.
- **iOS (`Info.plist`)**: `NSLocationWhenInUseUsageDescription`, `NSCameraUsageDescription`.
