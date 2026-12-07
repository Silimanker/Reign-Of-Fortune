namespace ReignOfFortune.Services;

public sealed class ToastService
{
    public sealed record ToastItem(Guid Id, string Message, bool IsError);

    private readonly List<ToastItem> _toasts = new();

    public IReadOnlyList<ToastItem> Toasts => _toasts;

    public event Action? Changed;

    public void Show(string message, bool isError = false)
    {
        var item = new ToastItem(Guid.NewGuid(), message, isError);
        _toasts.Add(item);
        Changed?.Invoke();
        _ = RemoveLaterAsync(item);
    }

    public void Success(string message) => Show(message);

    public void Error(string message) => Show(message, true);

    public void Dismiss(Guid id)
    {
        _toasts.RemoveAll(toast => toast.Id == id);
        Changed?.Invoke();
    }

    private async Task RemoveLaterAsync(ToastItem item)
    {
        await Task.Delay(6000);
        _toasts.RemoveAll(toast => toast.Id == item.Id);
        Changed?.Invoke();
    }
}
