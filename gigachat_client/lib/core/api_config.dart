class ApiConfig {
  // Для локального запуска на Android-эмуляторе: 'http://10.0.2.2:8000'
  // Для iOS-симулятора / Desktop / Web: 'http://localhost:8000'
  // Для продакшн-сервера: 'https://yourdomain.ru'
  static const String baseUrl = 'http://localhost:8000';

  // Должен совпадать с BACKEND_API_KEY в файле .env на сервере
  static const String apiKey = 'super-secret-key-for-your-clients';
}