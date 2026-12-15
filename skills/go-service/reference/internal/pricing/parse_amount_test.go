package pricing_test

import (
	"errors"
	"testing"

	"example.com/acme/example-service/internal/pricing"
)

func TestParseAmount(t *testing.T) {
	t.Parallel()

	tests := []struct {
		name    string
		raw     string
		wantErr error
	}{
		{name: "whole number", raw: "100", wantErr: nil},
		{name: "cents", raw: "100.50", wantErr: nil},
		{name: "fraction of a cent", raw: "10.001", wantErr: pricing.ErrAmountTooPrecise},
		{name: "huge negative exponent", raw: "1e-2000000000", wantErr: pricing.ErrAmountTooPrecise},
		{name: "huge exponent", raw: "1e2000000000", wantErr: pricing.ErrAmountInvalid},
		{name: "not a number", raw: "ten", wantErr: pricing.ErrAmountInvalid},
	}

	for _, testCase := range tests {
		t.Run(testCase.name, func(t *testing.T) {
			t.Parallel()

			_, err := pricing.ParseAmount(testCase.raw)
			if !errors.Is(err, testCase.wantErr) {
				t.Errorf("error = %v, want %v", err, testCase.wantErr)
			}
		})
	}
}
