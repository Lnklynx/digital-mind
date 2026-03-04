# Coding Style

> **Think deeply → Design minimally → Code clearly → Get it right once**
>
> Priority: **Correctness > Maintainability > Extensibility > Simplicity**
>
> When these conflict: favor the higher-priority property. Never trade correctness for brevity.

---

## Part 1 — Requirements

### Understand before building

Restate the requirement in your own words before writing any code.
Ask "why" until you reach the real problem, not just the stated one.

Always check these boundaries:

| Question                 | Examples                                      |
|--------------------------|-----------------------------------------------|
| Invalid input?           | null, empty, negative, wrong type             |
| Resource missing?        | 404 vs empty result — pick one, be consistent |
| Insufficient permission? | error vs hide — depends on security model     |
| Concurrent conflict?     | idempotency, optimistic lock, queue           |
| Performance limits?      | data volume, call frequency                   |

Common hidden requirements:

| Stated                 | Hidden                             |
|------------------------|------------------------------------|
| Add user               | duplicate handling, field masking  |
| Export data            | pagination, timeout, format        |
| Real-time notification | offline queue, rate limit, retry   |
| File upload            | size/type validation, storage path |

---

## Part 2 — Design

### Minimize first, extend only for known change vectors

```
Identify current need
  → Simplest design that solves it
  → Find real extension points (known, not imagined)
  → Open those points, close everything else
```

### Principles

| Principle | Rule                                                      |
|-----------|-----------------------------------------------------------|
| YAGNI     | Don't build what isn't needed now                         |
| KISS      | Simple by default; complexity requires justification      |
| DRY       | Abstract only after 3+ repetitions — earlier is premature |
| SOLID     | Single responsibility and open/closed are non-negotiable  |

### Hard limits

| Metric             | Limit      | Action when exceeded         |
|--------------------|------------|------------------------------|
| Function length    | ≤ 50 lines | Split                        |
| Nesting depth      | ≤ 3 levels | Flatten with early returns   |
| Parameters         | ≤ 4        | Wrap in a data object        |
| Class methods      | ≤ 10       | Review single responsibility |
| Abstraction layers | ≤ 3        | You're over-engineering      |

### Anti-patterns — never do these

| Anti-pattern          | Symptom                       | Fix                            |
|-----------------------|-------------------------------|--------------------------------|
| Premature abstraction | Interface before duplication  | Wait for 3 repetitions         |
| Compatibility layers  | `if version == 1 / 2 / 3`     | Delete old code, replace fully |
| Excess parameters     | > 4 args                      | Wrap in dataclass              |
| Hidden side effects   | Function mutates global state | Make it explicit or eliminate  |
| Magic numbers         | Hardcoded thresholds          | Named constants                |
| Speculative extension | "We might need this later"    | Only build for known changes   |

---

## Part 3 — Code

### Naming is documentation

If a name needs a comment to explain what it does, rename it.
Comments explain **why**, never **what**.

```python
# ❌ Name hides intent, comment explains what
def calc(items, tax=0.1):
    total = 0
    for item in items:  # iterate products
        total += item.price * item.quantity  # accumulate
    return total * (1 + tax)


# ✅ Name is self-evident, comment explains why
def calculate_total_with_tax(
        items: list[Item],
        tax_rate: Decimal = Decimal("0.1")
) -> Decimal:
    # Decimal arithmetic prevents floating-point errors in tax calculation
    subtotal = sum(item.price * item.quantity for item in items)
    return (subtotal * (1 + tax_rate)).quantize(Decimal("0.01"))
```

### Flatten with early returns

Nesting beyond 2 levels means the logic wasn't thought through.

```python
# ✅
def process_order(order: Order) -> Result:
    if not order.is_valid():
        return Result.error("invalid order")
    if order.is_expired():
        return Result.error("order expired")

    inventory.reserve(order.items)
    payment.charge(order.total)
    return Result.success(order.id)
```

### Clarity over cleverness

Code is read far more than it is written. Optimize for the reader.

---

## Part 4 — Error Handling

### Layer your exceptions

```python
# Business layer — handled at the top, user-facing
class BusinessError(Exception):
    def __init__(self, message: str, code: str = "BUSINESS_ERROR"):
        self.code = code
        super().__init__(message)


class ValidationError(BusinessError): ...


class ResourceNotFoundError(BusinessError): ...


class PermissionError(BusinessError): ...


# Infrastructure layer — must be caught and converted, never exposed
class InfrastructureError(Exception): ...


class DatabaseError(InfrastructureError): ...


class ExternalServiceError(InfrastructureError): ...
```

### Propagation rules

- Catch infrastructure errors at the boundary, convert to business errors
- Never swallow exceptions silently
- Never let lower layers decide how to present errors

```python
# ✅ Correct boundary
def transfer(from_acc, to_acc, amount):
    try:
        db.begin()
        from_acc.withdraw(amount)
        to_acc.deposit(amount)
        db.commit()
    except DatabaseError as e:
        db.rollback()
        raise TransferError("transfer failed") from e

# ❌ Swallowed
except Exception:
pass


# ❌ Wrong layer decides presentation
def withdraw(amount):
    if amount > self.balance:
        print("insufficient funds")
        return False
```

---

## Part 5 — Testing

### Layers: 70% unit / 20% integration / 10% e2e

### Name tests to describe behavior, not implementation

```python
# ✅
def test_should_fail_when_email_already_exists(self):


# ❌
def test_register_method(self):
    def test_email_validation_regex(self):
```

### AAA structure — every test

```python
def test_should_calculate_tax_correctly(self):
    # Arrange
    items = [Item(price=Decimal("100"), quantity=2), Item(price=Decimal("50"), quantity=1)]

    # Act
    result = calculate_total_with_tax(items, tax_rate=Decimal("0.1"))

    # Assert
    assert result == Decimal("275.00")
```

### What to test

| Condition                   | Action                             |
|-----------------------------|------------------------------------|
| Complex boundary conditions | Must test                          |
| Core business logic         | Must test                          |
| Bug fix                     | Write failing test first, then fix |
| Simple getters/setters      | Skip                               |

### Mock only external dependencies, not internals

---

## Part 6 — Refactoring

### Replace, don't layer

Old code is either deleted or fully replaced. Never add compatibility shims.

```python
# ❌ Carries history forever
def fetch_user(user_id, version=1, include_profile=False):
    if version == 1:
        return _v1_fetch(user_id)
    elif version == 2:
        return _v2_fetch(user_id, include_profile)


# ✅ Clean replacement
def fetch_user(user_id: str) -> User:
    return db.get(User, user_id)
```

### Rhythm: small steps, tests first, stoppable at any point

Each step must leave the codebase in a runnable state.

---

## Part 7 — Git

```
<type>(<scope>): <subject>    ← what
<body>                         ← why (not what)å
<footer>                       ← closes #issue
```

Types: `feat` `fix` `refactor` `docs` `test` `chore`

One intent per commit. No debug code. No unrelated changes.

---

## Checklist

**Before writing code**

- [ ] Do I understand the real requirement, not just the stated one?
- [ ] Are edge cases covered? (null, missing, permission, concurrency)
- [ ] Any hidden requirements identified?

**Before submitting**

- [ ] All functions ≤ 50 lines, nesting ≤ 3, parameters ≤ 4?
- [ ] Any compatibility layers or speculative abstractions? (remove them)
- [ ] Exceptions propagating correctly? Any swallowed?
- [ ] Core logic has tests? Test names describe behavior?
- [ ] Comments explain why, not what?