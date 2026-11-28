import 'package:shared_preferences/shared_preferences.dart';
import 'package:uuid/uuid.dart';

class SessionService {
  static const _sessionKey = 'gigachat_session_id';
  final _uuid = const Uuid();

  Future<String> getSessionId() async {
    final prefs = await SharedPreferences.getInstance();
    var sessionId = prefs.getString(_sessionKey);
    if (sessionId == null || sessionId.isEmpty) {
      sessionId = _uuid.v4();
      await prefs.setString(_sessionKey, sessionId);
    }
    return sessionId;
  }

  Future<String> resetSession() async {
    final prefs = await SharedPreferences.getInstance();
    final newSessionId = _uuid.v4();
    await prefs.setString(_sessionKey, newSessionId);
    return newSessionId;
  }
}