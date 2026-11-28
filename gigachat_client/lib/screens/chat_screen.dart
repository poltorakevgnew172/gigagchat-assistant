import 'package:flutter/material.dart';
import 'package:flutter_markdown/flutter_markdown.dart';
import 'package:file_picker/file_picker.dart';
import '../models/chat_message.dart';
import '../services/chat_api_service.dart';
import '../services/session_service.dart';

class ChatScreen extends StatefulWidget {
  const ChatScreen({super.key});

  @override
  State<ChatScreen> createState() => _ChatScreenState();
}

class _ChatScreenState extends State<ChatScreen> {
  final _apiService = ChatApiService();
  final _sessionService = SessionService();
  final _textController = TextEditingController();
  final _scrollController = ScrollController();

  final List<ChatMessage> _messages = [];
  String? _sessionId;
  bool _isLoading = false;
  bool _isHistoryLoading = true;

  @override
  void initState() {
    super.initState();
    _initSession();
  }

  Future<void> _initSession() async {
    final id = await _sessionService.getSessionId();
    _sessionId = id;

    try {
      final history = await _apiService.fetchHistory(id);
      if (!mounted) return;

      setState(() {
        if (history.isNotEmpty) {
          _messages.addAll(history);
        } else {
          _messages.add(
            ChatMessage(
              text: 'Привет! Я твой GigaChat-ассистент. Могу помочь с задачами, финансами и твоими документами.',
              isUser: false,
            ),
          );
        }
        _isHistoryLoading = false;
      });
      _scrollToBottom();
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _isHistoryLoading = false;
        _messages.add(
          ChatMessage(
            text: 'Не удалось загрузить историю переписки. Проверьте подключение к серверу.',
            isUser: false,
            isError: true,
          ),
        );
      });
    }
  }

  Future<void> _startNewChat() async {
    final newId = await _sessionService.resetSession();
    setState(() {
      _sessionId = newId;
      _messages.clear();
      _messages.add(
        ChatMessage(
          text: 'Начат новый диалог. Контекст очищен.',
          isUser: false,
        ),
      );
    });
  }

  Future<void> _pickAndUploadFile() async {
    if (_sessionId == null || _isLoading) return;

    final result = await FilePicker.pickFiles(
      type: FileType.custom,
      allowedExtensions: ['pdf', 'txt', 'md'],
    );

    if (result != null && result.files.single.path != null) {
      final file = result.files.single;
      setState(() => _isLoading = true);
      try {
        final chunks = await _apiService.uploadDocument(
          _sessionId!,
          file.path!,
          file.name,
        );
        setState(() {
          _messages.add(
            ChatMessage(
              text: 'Файл **${file.name}** загружен и проиндексирован ($chunks фрагментов). Можешь задавать по нему вопросы!',
              isUser: false,
            ),
          );
        });
      } catch (e) {
        setState(() {
          _messages.add(
            ChatMessage(
              text: 'Ошибка загрузки файла: $e',
              isUser: false,
              isError: true,
            ),
          );
        });
      } finally {
        setState(() => _isLoading = false);
        _scrollToBottom();
      }
    }
  }

  Future<void> _sendMessage() async {
    final text = _textController.text.trim();
    if (text.isEmpty || _isLoading || _sessionId == null) return;

    _textController.clear();
    final assistantMessage = ChatMessage(text: '', isUser: false);

    setState(() {
      _messages.add(ChatMessage(text: text, isUser: true));
      _messages.add(assistantMessage);
      _isLoading = true;
    });
    _scrollToBottom();

    try {
      final stream = _apiService.sendMessageStream(
        sessionId: _sessionId!,
        prompt: text,
      );

      await for (final chunk in stream) {
        setState(() {
          assistantMessage.text += chunk;
        });
        _scrollToBottom();
      }
    } catch (e) {
      setState(() {
        if (assistantMessage.text.isEmpty) {
          _messages.remove(assistantMessage);
        }
        _messages.add(
          ChatMessage(
            text: e.toString().replaceAll('Exception: ', ''),
            isUser: false,
            isError: true,
          ),
        );
      });
    } finally {
      setState(() => _isLoading = false);
      _scrollToBottom();
    }
  }

  void _scrollToBottom() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scrollController.hasClients) {
        _scrollController.animateTo(
          _scrollController.position.maxScrollExtent,
          duration: const Duration(milliseconds: 250),
          curve: Curves.easeOut,
        );
      }
    });
  }

  @override
  void dispose() {
    _textController.dispose();
    _scrollController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('GigaChat Assistant'),
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh),
            tooltip: 'Новый чат',
            onPressed: _isLoading ? null : _startNewChat,
          ),
        ],
      ),
      body: Column(
        children: [
          Expanded(
            child: _isHistoryLoading
                ? const Center(child: CircularProgressIndicator())
                : ListView.builder(
                    controller: _scrollController,
                    padding: const EdgeInsets.all(16),
                    itemCount: _messages.length,
                    itemBuilder: (context, index) => _buildMessageBubble(_messages[index]),
                  ),
          ),
          _buildInputArea(),
        ],
      ),
    );
  }

  Widget _buildMessageBubble(ChatMessage msg) {
    final alignment = msg.isUser ? Alignment.centerRight : Alignment.centerLeft;
    final bgColor = msg.isError
        ? Colors.red.shade100
        : msg.isUser
            ? Theme.of(context).colorScheme.primaryContainer
            : Theme.of(context).colorScheme.surfaceContainerHighest;

    return Align(
      alignment: alignment,
      child: Container(
        margin: const EdgeInsets.only(bottom: 12),
        padding: const EdgeInsets.all(12),
        constraints: BoxConstraints(
          maxWidth: MediaQuery.of(context).size.width * 0.82,
        ),
        decoration: BoxDecoration(
          color: bgColor,
          borderRadius: BorderRadius.circular(16),
        ),
        child: msg.isUser
            ? Text(msg.text, style: const TextStyle(fontSize: 16))
            : msg.text.isEmpty
                ? const SizedBox(
                    width: 24,
                    height: 16,
                    child: LinearProgressIndicator(),
                  )
                : MarkdownBody(
                    data: msg.text,
                    selectable: true,
                  ),
      ),
    );
  }

  Widget _buildInputArea() {
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.all(10),
        child: Row(
          children: [
            IconButton(
              onPressed: _isLoading ? null : _pickAndUploadFile,
              icon: const Icon(Icons.attach_file),
              tooltip: 'Прикрепить PDF или TXT',
            ),
            Expanded(
              child: TextField(
                controller: _textController,
                textInputAction: TextInputAction.send,
                onSubmitted: (_) => _sendMessage(),
                maxLines: 4,
                minLines: 1,
                decoration: InputDecoration(
                  hintText: 'Напиши сообщение...',
                  border: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(24),
                  ),
                  contentPadding: const EdgeInsets.symmetric(
                    horizontal: 16,
                    vertical: 10,
                  ),
                ),
              ),
            ),
            const SizedBox(width: 8),
            IconButton.filled(
              onPressed: _isLoading ? null : _sendMessage,
              icon: const Icon(Icons.send),
            ),
          ],
        ),
      ),
    );
  }
}