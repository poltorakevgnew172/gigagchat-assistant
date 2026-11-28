import 'package:flutter/material.dart';
import '../models/finance_models.dart';
import '../services/chat_api_service.dart';
import '../services/session_service.dart';

class FinanceScreen extends StatefulWidget {
  const FinanceScreen({super.key});

  @override
  State<FinanceScreen> createState() => _FinanceScreenState();
}

class _FinanceScreenState extends State<FinanceScreen> {
  final _apiService = ChatApiService();
  final _sessionService = SessionService();

  FinanceSummary? _summary;
  String? _sessionId;
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _loadData();
  }

  Future<void> _loadData() async {
    setState(() => _isLoading = true);
    try {
      _sessionId ??= await _sessionService.getSessionId();
      final data = await _apiService.fetchFinanceSummary(_sessionId!);
      if (mounted) setState(() => _summary = data);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Ошибка загрузки финансов: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  Future<void> _deleteTx(FinanceTransaction tx) async {
    if (_sessionId == null) return;
    await _apiService.deleteTransaction(_sessionId!, tx.id);
    _loadData();
  }

  Future<void> _showAddDialog() async {
    String txType = 'expense';
    final amountCtrl = TextEditingController();
    final categoryCtrl = TextEditingController();
    final descCtrl = TextEditingController();

    final saved = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => AlertDialog(
          title: const Text('Новая операция'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                SegmentedButton<String>(
                  segments: const [
                    ButtonSegment(value: 'expense', label: Text('Расход')),
                    ButtonSegment(value: 'income', label: Text('Доход')),
                  ],
                  selected: {txType},
                  onSelectionChanged: (val) => setDialogState(() => txType = val.first),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: amountCtrl,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  decoration: const InputDecoration(labelText: 'Сумма (₽)'),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: categoryCtrl,
                  decoration: const InputDecoration(hintText: 'Категория (Продукты, Зарплата)'),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: descCtrl,
                  decoration: const InputDecoration(hintText: 'Комментарий (необязательно)'),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Отмена')),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, true),
              child: const Text('Сохранить'),
            ),
          ],
        ),
      ),
    );

    if (saved == true && _sessionId != null) {
      final amount = double.tryParse(amountCtrl.text.replaceAll(',', '.')) ?? 0;
      final category = categoryCtrl.text.trim();
      if (amount > 0 && category.isNotEmpty) {
        await _apiService.createTransaction(
          sessionId: _sessionId!,
          txType: txType,
          amount: amount,
          category: category,
          description: descCtrl.text.trim(),
        );
        _loadData();
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Финансы (30 дней)'),
        actions: [
          IconButton(icon: const Icon(Icons.refresh), onPressed: _loadData),
        ],
      ),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : _summary == null
              ? const Center(child: Text('Нет данных'))
              : RefreshIndicator(
                  onRefresh: _loadData,
                  child: ListView(
                    padding: const EdgeInsets.all(16),
                    children: [
                      _buildBalanceCard(_summary!),
                      if (_summary!.expensesByCategory.isNotEmpty) ...[
                        const SizedBox(height: 20),
                        const Text(
                          'Расходы по категориям',
                          style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
                        ),
                        const SizedBox(height: 12),
                        ..._summary!.expensesByCategory.entries.map(
                          (e) => _buildCategoryRow(e.key, e.value, _summary!.totalExpense),
                        ),
                      ],
                      const SizedBox(height: 20),
                      const Text(
                        'Последние операции',
                        style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
                      ),
                      const SizedBox(height: 8),
                      if (_summary!.recentTransactions.isEmpty)
                        const Padding(
                          padding: EdgeInsets.symmetric(vertical: 24),
                          child: Text(
                            'Операций пока нет. Напиши в чате «Потратил 500 ₽ на кофе» или нажми +',
                            textAlign: TextAlign.center,
                            style: TextStyle(color: Colors.grey),
                          ),
                        )
                      else
                        ..._summary!.recentTransactions.map(_buildTransactionTile),
                    ],
                  ),
                ),
      floatingActionButton: FloatingActionButton(
        onPressed: _showAddDialog,
        child: const Icon(Icons.add),
      ),
    );
  }

  Widget _buildBalanceCard(FinanceSummary s) {
    return Card(
      elevation: 2,
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          children: [
            const Text('Баланс за месяц', style: TextStyle(color: Colors.grey)),
            const SizedBox(height: 4),
            Text(
              '${s.balance.toStringAsFixed(0)} ₽',
              style: const TextStyle(fontSize: 32, fontWeight: FontWeight.bold),
            ),
            const Divider(height: 24),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceAround,
              children: [
                Column(
                  children: [
                    const Text('Доходы', style: TextStyle(color: Colors.grey)),
                    Text(
                      '+${s.totalIncome.toStringAsFixed(0)} ₽',
                      style: const TextStyle(
                        color: Colors.green,
                        fontWeight: FontWeight.bold,
                        fontSize: 16,
                      ),
                    ),
                  ],
                ),
                Column(
                  children: [
                    const Text('Расходы', style: TextStyle(color: Colors.grey)),
                    Text(
                      '-${s.totalExpense.toStringAsFixed(0)} ₽',
                      style: const TextStyle(
                        color: Colors.redAccent,
                        fontWeight: FontWeight.bold,
                        fontSize: 16,
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildCategoryRow(String category, double amount, double total) {
    final ratio = total > 0 ? (amount / total).clamp(0.0, 1.0) : 0.0;
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(category, style: const TextStyle(fontWeight: FontWeight.w500)),
              Text('${amount.toStringAsFixed(0)} ₽ (${(ratio * 100).toStringAsFixed(0)}%)'),
            ],
          ),
          const SizedBox(height: 4),
          ClipRRect(
            borderRadius: BorderRadius.circular(4),
            child: LinearProgressIndicator(value: ratio, minHeight: 8),
          ),
        ],
      ),
    );
  }

  Widget _buildTransactionTile(FinanceTransaction tx) {
    final isIncome = tx.type == 'income';
    return Dismissible(
      key: ValueKey(tx.id),
      direction: DismissDirection.endToStart,
      onDismissed: (_) => _deleteTx(tx),
      background: Container(
        alignment: Alignment.centerRight,
        padding: const EdgeInsets.only(right: 20),
        color: Colors.red.shade400,
        child: const Icon(Icons.delete, color: Colors.white),
      ),
      child: ListTile(
        contentPadding: EdgeInsets.zero,
        leading: CircleAvatar(
          backgroundColor: isIncome ? Colors.green.withValues(alpha: 0.15) : Colors.red.withValues(alpha: 0.15),
          child: Icon(
            isIncome ? Icons.arrow_downward : Icons.arrow_upward,
            color: isIncome ? Colors.green : Colors.redAccent,
          ),
        ),
        title: Text(tx.category),
        subtitle: tx.description.isNotEmpty ? Text(tx.description) : null,
        trailing: Text(
          '${isIncome ? '+' : '-'}${tx.amount.toStringAsFixed(0)} ₽',
          style: TextStyle(
            fontWeight: FontWeight.bold,
            fontSize: 15,
            color: isIncome ? Colors.green : Colors.redAccent,
),
),
),
);
}
}