"""Monthly account cost alerts. The recipient is supplied at deployment."""

from aws_cdk import CfnParameter, Stack, aws_budgets as budgets


def monthly_budget(stack: Stack):
    email = CfnParameter(
        stack,
        "BudgetEmail",
        type="String",
        no_echo=True,
        allowed_pattern=r"[^@\s]+@[^@\s]+\.[^@\s]+",
        description="AWS Budgets email recipient",
    )
    amount = CfnParameter(stack, "BudgetUSD", type="Number", default=30, min_value=1)
    budget = budgets.CfnBudget
    notices = [
        budget.NotificationWithSubscribersProperty(
            notification=budget.NotificationProperty(
                notification_type="ACTUAL",
                comparison_operator="GREATER_THAN",
                threshold=threshold,
                threshold_type="PERCENTAGE",
            ),
            subscribers=[
                budget.SubscriberProperty(
                    subscription_type="EMAIL", address=email.value_as_string
                )
            ],
        )
        for threshold in (50, 90)
    ]
    return budget(
        stack,
        "MonthlyBudget",
        budget=budget.BudgetDataProperty(
            budget_name=f"{stack.stack_name}-monthly",
            budget_type="COST",
            time_unit="MONTHLY",
            budget_limit=budget.SpendProperty(
                amount=amount.value_as_number, unit="USD"
            ),
        ),
        notifications_with_subscribers=notices,
    )
