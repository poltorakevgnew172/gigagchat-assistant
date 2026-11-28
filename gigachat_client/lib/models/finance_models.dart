class FinanceTransaction {
  final int id;
  final String type;
  final double amount;
  final String category;
  final String description;

  FinanceTransaction({
    required this.id,
    required this.type,
    required this.amount,
    required this.category,
    required this.description,
  });

  factory FinanceTransaction.fromJson(Map<String, dynamic> json) {
    return FinanceTransaction(
      id: json['id'] as int,
      type: json['type'] as String,
      amount: (json['amount'] as num).toDouble(),
      category: json['category'] as String,
      description: json['description'] as String? ?? '',
    );
  }
}

class FinanceSummary {
  final double totalIncome;
  final double totalExpense;
  final double balance;
  final Map<String, double> expensesByCategory;
  final List<FinanceTransaction> recentTransactions;

  FinanceSummary({
    required this.totalIncome,
    required this.totalExpense,
    required this.balance,
    required this.expensesByCategory,
    required this.recentTransactions,
  });

  factory FinanceSummary.fromJson(Map<String, dynamic> json) {
    final rawCats = json['expenses_by_category'] as Map<String, dynamic>? ?? {};
    final cats = rawCats.map((k, v) => MapEntry(k, (v as num).toDouble()));

    final rawList = json['recent_transactions'] as List<dynamic>? ?? [];
    final txs = rawList
        .map((e) => FinanceTransaction.fromJson(e as Map<String, dynamic>))
        .toList();

    return FinanceSummary(
      totalIncome: (json['total_income'] as num).toDouble(),
      totalExpense: (json['total_expense'] as num).toDouble(),
      balance: (json['balance'] as num).toDouble(),
      expensesByCategory: cats,
      recentTransactions: txs,
    );
  }
}