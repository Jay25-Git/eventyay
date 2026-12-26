import datetime
from decimal import Decimal
from typing import NamedTuple

import pytest
from django.utils.timezone import now
from django_scopes import scopes_disabled

from eventyay.base.models import Event, Organizer, Product, ProductCategory, Quota
from eventyay.presale.views.widget import parse_id_list


class Shop(NamedTuple):
    url: str
    category: ProductCategory
    ticket: Product


@pytest.fixture
def shop(db) -> Shop:
    with scopes_disabled():
        organizer = Organizer.objects.create(name='CCC', slug='ccc')
        event = Event.objects.create(
            organizer=organizer,
            name='30C3',
            slug='30c3',
            date_from=now() + datetime.timedelta(days=365),
            live=True,
            tickets_published=True,
            currency='EUR',
            sales_channels=['web'],
        )
        category = ProductCategory.objects.create(event=event, name='Everything', position=0)
        ticket = Product.objects.create(event=event, name='Ticket', category=category, default_price=Decimal('23'))
        quota = Quota.objects.create(event=event, name='Tickets', size=5)
        quota.products.add(ticket)
    return Shop(url='/ccc/30c3/widget/product_list', category=category, ticket=ticket)


def listed_product_ids(response) -> list[int]:
    return [item['id'] for group in response.json()['items_by_category'] for item in group['items']]


@pytest.mark.parametrize(
    ('value', 'expected'),
    [
        ('1,2,3', [1, 2, 3]),
        ('1,abc,3', [1, 3]),
        ('abc', []),
        ('', []),
        ('1,', [1]),
        (',,', []),
        (' 1', []),
        ('-1', []),
        ('1.5', []),
        ('\u00b2', []),
        ('\u0663', []),
    ],
)
def test_parse_id_list(value: str, expected: list[int]):
    assert parse_id_list(value) == expected


def test_product_list_without_filters(client, shop: Shop):
    response = client.get(shop.url)
    assert response.status_code == 200
    assert listed_product_ids(response) == [shop.ticket.pk]


@pytest.mark.parametrize('parameter', ['categories', 'items', 'products'])
@pytest.mark.parametrize('value', ['abc', 'abc,def', '\u00b2', '99999999999999999999'])
def test_product_list_ignores_non_numeric_ids(client, shop: Shop, parameter: str, value: str):
    response = client.get(shop.url, {parameter: value})
    assert response.status_code == 200
    assert listed_product_ids(response) == []


def test_product_list_with_empty_categories_matches_nothing(client, shop: Shop):
    response = client.get(shop.url, {'categories': ''})
    assert response.status_code == 200
    assert listed_product_ids(response) == []


def test_product_list_filters_by_valid_category(client, shop: Shop):
    response = client.get(shop.url, {'categories': str(shop.category.pk)})
    assert response.status_code == 200
    assert listed_product_ids(response) == [shop.ticket.pk]


@pytest.mark.parametrize('suffix', [',', ',abc', ',,'])
def test_product_list_keeps_valid_ids_next_to_invalid_ones(client, shop: Shop, suffix: str):
    category_response = client.get(shop.url, {'categories': f'{shop.category.pk}{suffix}'})
    assert category_response.status_code == 200
    assert listed_product_ids(category_response) == [shop.ticket.pk]

    items_response = client.get(shop.url, {'items': f'{shop.ticket.pk}{suffix}'})
    assert items_response.status_code == 200
    assert listed_product_ids(items_response) == [shop.ticket.pk]
