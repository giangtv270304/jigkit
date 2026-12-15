package pricing_test

import (
	"errors"
	"testing"

	"example.com/acme/example-service/internal/pricing"
	"github.com/shopspring/decimal"
)

func testRule() pricing.Rule {
	return pricing.Rule{MinAmount: decimal.RequireFromString("10"), MaxAmount: decimal.RequireFromString("1000"), FeeBps: 150}
}

func TestNewQuote(t *testing.T) {
	t.Parallel()

	tests := []struct {
		name      string
		amount    string
		wantFee   string
		wantTotal string
	}{
		{name: "fee is a share of the amount", amount: "100", wantFee: "1.5", wantTotal: "101.5"},
		{name: "fee is rounded to cents", amount: "10.01", wantFee: "0.15", wantTotal: "10.16"},
		{name: "minimum amount is accepted", amount: "10", wantFee: "0.15", wantTotal: "10.15"},
	}

	for _, testCase := range tests {
		t.Run(testCase.name, func(t *testing.T) {
			t.Parallel()

			quote, err := pricing.NewQuote(decimal.RequireFromString(testCase.amount), testRule())
			if err != nil {
				t.Fatalf("new quote: %v", err)
			}

			if !quote.Fee.Equal(decimal.RequireFromString(testCase.wantFee)) {
				t.Errorf("fee = %s, want %s", quote.Fee, testCase.wantFee)
			}

			if !quote.Total.Equal(decimal.RequireFromString(testCase.wantTotal)) {
				t.Errorf("total = %s, want %s", quote.Total, testCase.wantTotal)
			}
		})
	}
}

func TestNewQuoteRejects(t *testing.T) {
	t.Parallel()

	tests := []struct {
		name    string
		amount  string
		wantErr error
	}{
		{name: "below the minimum", amount: "9.99", wantErr: pricing.ErrAmountTooLow},
		{name: "negative amount", amount: "-5", wantErr: pricing.ErrAmountTooLow},
		{name: "above the maximum", amount: "1000.01", wantErr: pricing.ErrAmountTooHigh},
	}

	for _, testCase := range tests {
		t.Run(testCase.name, func(t *testing.T) {
			t.Parallel()

			_, err := pricing.NewQuote(decimal.RequireFromString(testCase.amount), testRule())
			if !errors.Is(err, testCase.wantErr) {
				t.Errorf("error = %v, want %v", err, testCase.wantErr)
			}
		})
	}
}
