class TodoTask {
  final int id;
  final String title;
  bool isDone;

  TodoTask({
    required this.id,
    required this.title,
    required this.isDone,
  });

  factory TodoTask.fromJson(Map<String, dynamic> json) {
    return TodoTask(
      id: json['id'] as int,
      title: json['title'] as String,
      isDone: json['is_done'] as bool,
    );
  }
}