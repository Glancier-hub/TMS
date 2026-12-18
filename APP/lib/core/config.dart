// Emulator Android: 10.0.2.2. Máy thật: IP LAN, ví dụ http://192.168.1.248:8000/api/v1
const baseUrl = String.fromEnvironment(
  'API_URL',
  defaultValue: 'http://127.0.0.1:8000/api/v1',
);