package gateway

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"errors"
	"strings"
	"time"
)

// Claims Keycloak OIDC / JWT token yapısıyla birebir uyumlu kullanıcı kimlik bilgisidir.
type Claims struct {
	Sub         string `json:"sub"`
	Username    string `json:"preferred_username"`
	Exp         int64  `json:"exp"`
	RealmAccess struct {
		Roles []string `json:"roles"`
	} `json:"realm_access"`
}

// JWTVerifier HS256 imzalı Keycloak uyumlu JWT token'larını doğrular.
type JWTVerifier struct {
	Secret   []byte
	Enforced bool
}

var (
	ErrMissingToken = errors.New("missing bearer token")
	ErrInvalidToken = errors.New("invalid jwt token")
	ErrExpiredToken = errors.New("jwt token expired")
)

// SignHS256 test ve yerel demo token üretimi için standart HS256 JWT imzalar.
func SignHS256(claims Claims, secret []byte) (string, error) {
	header := base64.RawURLEncoding.EncodeToString([]byte(`{"alg":"HS256","typ":"JWT"}`))
	payloadBytes, err := json.Marshal(claims)
	if err != nil {
		return "", err
	}
	payload := base64.RawURLEncoding.EncodeToString(payloadBytes)
	signingInput := header + "." + payload
	mac := hmac.New(sha256.New, secret)
	_, _ = mac.Write([]byte(signingInput))
	sig := base64.RawURLEncoding.EncodeToString(mac.Sum(nil))
	return signingInput + "." + sig, nil
}

// Verify Bearer başlığından JWT'yi çözer, imzayı ve geçerlilik süresini doğrular.
func (v *JWTVerifier) Verify(authHeader string, now time.Time) (Claims, error) {
	if !strings.HasPrefix(authHeader, "Bearer ") {
		return Claims{}, ErrMissingToken
	}
	token := strings.TrimSpace(strings.TrimPrefix(authHeader, "Bearer "))
	parts := strings.Split(token, ".")
	if len(parts) != 3 {
		return Claims{}, ErrInvalidToken
	}

	signingInput := parts[0] + "." + parts[1]
	mac := hmac.New(sha256.New, v.Secret)
	_, _ = mac.Write([]byte(signingInput))
	expectedSig := mac.Sum(nil)
	gotSig, err := base64.RawURLEncoding.DecodeString(parts[2])
	if err != nil || !hmac.Equal(expectedSig, gotSig) {
		return Claims{}, ErrInvalidToken
	}

	payloadJSON, err := base64.RawURLEncoding.DecodeString(parts[1])
	if err != nil {
		return Claims{}, ErrInvalidToken
	}
	var c Claims
	if err := json.Unmarshal(payloadJSON, &c); err != nil {
		return Claims{}, ErrInvalidToken
	}
	if c.Exp > 0 && now.Unix() > c.Exp {
		return Claims{}, ErrExpiredToken
	}
	return c, nil
}

// RequiredRole yol ve HTTP metoduna göre gereken minimum KALKAN rolünü belirler (Bölüm 15).
// [ÖĞREN] Rol hiyerarşisi: admin > operator > viewer
func RequiredRole(method, path string) string {
	if method == "GET" || method == "HEAD" || method == "OPTIONS" {
		return "viewer"
	}
	if strings.HasPrefix(path, "/api/plans/") ||
		strings.HasPrefix(path, "/api/alerts/") ||
		strings.HasPrefix(path, "/api/orchestrator/") ||
		strings.HasPrefix(path, "/api/telemetry/") {
		return "operator"
	}
	return "admin"
}

var roleRank = map[string]int{
	"viewer":   1,
	"operator": 2,
	"admin":    3,
}

func HasRole(userRoles []string, required string) bool {
	need := roleRank[required]
	if need == 0 {
		return true
	}
	for _, r := range userRoles {
		if roleRank[strings.ToLower(r)] >= need {
			return true
		}
	}
	return false
}
