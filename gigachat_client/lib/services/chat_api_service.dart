import 'dart:async';
import 'dart:convert';
import 'package:dio/dio.dart';
import '../core/api_config.dart';
import '../models/chat_message.dart';
import '../models/todo_task.dart';
import '../models/finance_models.dart';

class ChatApiService {
  late final Dio _dio;

  ChatApiService() {
    _dio = Dio(
      BaseOptions(
        baseUrl: ApiConfig.baseUrl,
        connectTimeout: const Duration(seconds: 10),
        receiveTimeout: const Duration(seconds: 60),
        headers: {
          'Content-Type': 'application/json',
          'X-API-Key': ApiConfig.apiKey,
        },
      ),
    );
  }

  // --- Чат и Стриминг ---

  Stream<String> sendMessageStream({
    required String sessionId,
    required String prompt,
  }) async* {
    try {
      final response = await _dio.post<ResponseBody>(
        '/api/v1/chat/stream',
        data: {
          'session_id': sessionId,
          'prompt': prompt,
        },
        options: Options(
          responseType: ResponseType.stream,
          headers: {'Accept': 'text/event-stream'},
        ),
      );

      final lines = response.data!.stream
          .cast<List<int>>()
          .transform(utf8.decoder)
          .transform(const LineSplitter());

      await for (final line in lines) {
        if (line.startsWith('data: ')) {
          final payload = line.substring(6).trim();
          if (payload == '[DONE]') break;

          final jsonMap = jsonDecode(payload) as Map<String, dynamic>;
          if (jsonMap.containsKey('error')) {
            throw Exception(jsonMap['error']);
          }
          if (jsonMap.containsKey('content')) {
            yield jsonMap['content'] as String;
          }
        }
      }
    } on DioException catch (e) {
      if (e.response?.statusCode == 401) {
        throw Exception('Ошибка авторизации: неверный API-ключ');
      } else if (e.response?.statusCode == 429) {
        throw Exception('Слишком много запросов. Подождите минуту.');
      }
      throw Exception('Ошибка сети: ${e.message}');
    }
  }

  Future<List<ChatMessage>> fetchHistory(String sessionId, {int limit = 30}) async {
    final response = await _dio.get(
      '/api/v1/history/$sessionId',
      queryParameters: {'limit': limit},
    );

    final list = response.data['messages'] as List<dynamic>;
    return list.map((item) {
      final map = item as Map<String, dynamic>;
      return ChatMessage(
        text: map['content'] as String,
        isUser: map['role'] == 'user',
        timestamp: DateTime.tryParse(map['created_at'] as String? ?? ''),
      );
    }).toList();
  }

  // --- Загрузка документов (RAG) ---

  Future<int> uploadDocument(String sessionId, String filePath, String fileName) async {
    final formData = FormData.fromMap({
      'file': await MultipartFile.fromFile(filePath, filename: fileName),
    });

    final response = await _dio.post(
      '/api/v1/documents/$sessionId',
      data: formData,
    );

    return response.data['chunks_created'] as int;
  }

  // --- Задачи ---

  Future<List<TodoTask>> fetchTasks(String sessionId) async {
    final response = await _dio.get('/api/v1/tasks/$sessionId');
    final list = response.data['tasks'] as List<dynamic>;
    return list.map((e) => TodoTask.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<TodoTask> createTask(String sessionId, String title) async {
    final response = await _dio.post(
      '/api/v1/tasks/$sessionId',
      data: {'title': title},
    );
    return TodoTask.fromJson(response.data['task'] as Map<String, dynamic>);
  }

  Future<void> toggleTask(String sessionId, int taskId, bool isDone) async {
    await _dio.patch(
      '/api/v1/tasks/$sessionId/$taskId',
      data: {'is_done': isDone},
    );
  }

  Future<void> deleteTask(String sessionId, int taskId) async {
    await _dio.delete('/api/v1/tasks/$sessionId/$taskId');
  }

  // --- Финансы ---

  Future<FinanceSummary> fetchFinanceSummary(String sessionId, {int days = 30}) async {
    final response = await _dio.get(
      '/api/v1/finance/$sessionId',
      queryParameters: {'days': days},
    );
    return FinanceSummary.fromJson(response.data as Map<String, dynamic>);
  }

  Future<void> createTransaction({
    required String sessionId,
    required String txType,
    required double amount,
    required String category,
    String description = '',
  }) async {
    await _dio.post(
      '/api/v1/finance/$sessionId',
      data: {
        'tx_type': txType,
        'amount': amount,
        'category': category,
        'description': description,
      },
    );
  }

  Future<void> deleteTransaction(String sessionId, int txId) async {
    await _dio.delete('/api/v1/finance/$sessionId/$txId');
  }
}