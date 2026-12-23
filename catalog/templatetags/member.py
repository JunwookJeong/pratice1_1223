"""회원 등급의 할인율과 회원가. 화면 코드는 할인율 설정을 직접 읽지 않고 여기를 거친다.

    {% load member %}
    {{ product.price|member_price:member_tier|won }}
    {{ member_tier|discount_rate }}%
"""

from django import template
from django.conf import settings

register = template.Library()


@register.filter
def discount_rate(tier):
    """회원 등급의 할인율(%)."""
    return settings.MEMBER_DISCOUNT_RATES[tier]


@register.filter
def member_price(price, tier):
    """정가와 회원 등급으로 회원가(원)를 계산한다."""
    discounted = price * (100 - discount_rate(tier)) // 100
    return discounted - discounted % 10  # 10원 미만 버림
