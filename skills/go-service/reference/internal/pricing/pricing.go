package pricing

import (
	"errors"

	"github.com/shopspring/decimal"
)

const (
	moneyDecimalPlaces = 2
	basisPoints        = 10_000
)

var (
	ErrAmountInvalid    = errors.New("amount is not a plain decimal number")
	ErrAmountTooLow     = errors.New("amount is below the minimum")
	ErrAmountTooHigh    = errors.New("amount is above the maximum")
	ErrAmountTooPrecise = errors.New("amount has too many decimal places")
)

type Rule struct {
	MinAmount decimal.Decimal
	MaxAmount decimal.Decimal
	FeeBps    int64
}

type Quote struct {
	Amount decimal.Decimal
	Fee    decimal.Decimal
	Total  decimal.Decimal
}

func ParseAmount(raw string) (decimal.Decimal, error) {
	amount, err := decimal.NewFromString(raw)
	if err != nil || amount.Exponent() > 0 {
		return decimal.Zero, ErrAmountInvalid
	}

	if amount.Exponent() < -moneyDecimalPlaces {
		return decimal.Zero, ErrAmountTooPrecise
	}

	return amount, nil
}

func NewQuote(amount decimal.Decimal, rule Rule) (*Quote, error) {
	if !amount.IsPositive() || amount.LessThan(rule.MinAmount) {
		return nil, ErrAmountTooLow
	}

	if amount.GreaterThan(rule.MaxAmount) {
		return nil, ErrAmountTooHigh
	}

	fee := amount.
		Mul(decimal.NewFromInt(rule.FeeBps)).
		Div(decimal.NewFromInt(basisPoints)).
		Round(moneyDecimalPlaces)

	return &Quote{
		Amount: amount,
		Fee:    fee,
		Total:  amount.Add(fee),
	}, nil
}
