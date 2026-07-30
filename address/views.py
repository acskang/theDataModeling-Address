"""주소 검색/조회 뷰. 설계 근거: doc/design/address-search-design-proposal.md §1~§5.

기존 프로젝트 관례(Django 서버 렌더 템플릿 + htmx, templates/base.html 확장) 그대로 따른다
(source_data/views.py, dashboard/views.py와 동일한 패턴).
"""

from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from .forms import AddressSearchForm, _distinct_choices
from .models import Address, AdministrativeRegion, Building, DetailAddress, RegionMapping, RoadName
from .services import format_address_display

RESULTS_PER_PAGE = 20


@require_GET
def search(request):
    """설계안 §1/§5/§7/§9. 빈 상태 5가지(검색 전 / 도로명 원천 미확보 / 부가정보
    원천 미확보(건물명 검색 시) / 영문 원천 미확보(영문 검색 시) / 진짜 결과 없음)를
    여기서 구분한다."""
    roadname_exists = RoadName.objects.exists()
    searched = bool(request.GET)
    form = AddressSearchForm(request.GET or None)

    page_obj = None
    results = None
    querystring = ''
    building_name_searched = False
    additional_info_missing = False
    english_searched = False
    english_info_missing = False

    if roadname_exists and searched and form.is_valid():
        qs = Address.objects.select_related(
            'road_segment__road_name', 'road_segment__road_name__english_info', 'additional_info',
        ).filter(
            road_segment__road_name__sido_name=form.cleaned_data['sido'],
            road_segment__road_name__sigungu_name=form.cleaned_data['sigungu'],
        )
        if not form.cleaned_data['include_abolished']:
            qs = qs.filter(is_active=True)

        road_name_query = form.cleaned_data['road_name'].strip()
        if road_name_query:
            qs = qs.filter(road_segment__road_name__name__icontains=road_name_query)

        main_no, sub_no = form.parse_building_no()
        if main_no is not None:
            qs = qs.filter(building_main_no=main_no)
        if sub_no is not None:
            qs = qs.filter(building_sub_no=sub_no)

        building_name_query = form.cleaned_data['building_name'].strip()
        if building_name_query:
            building_name_searched = True
            additional_info_missing = not qs.filter(additional_info__isnull=False).exists()
            qs = qs.filter(
                Q(additional_info__building_register_name__icontains=building_name_query)
                | Q(additional_info__sigungu_building_name__icontains=building_name_query)
            )

        english_query = form.cleaned_data['english_query'].strip()
        if english_query:
            english_searched = True
            english_info_missing = not qs.filter(
                Q(road_segment__road_name__english_info__isnull=False)
                | Q(jibuns__legal_region__english_info__isnull=False)
            ).exists()
            qs = qs.filter(
                Q(road_segment__road_name__english_info__english_name__icontains=english_query)
                | Q(
                    jibuns__is_representative=True,
                    jibuns__legal_region__english_info__english_sido_name__icontains=english_query,
                )
                | Q(
                    jibuns__is_representative=True,
                    jibuns__legal_region__english_info__english_sigungu_name__icontains=english_query,
                )
                | Q(
                    jibuns__is_representative=True,
                    jibuns__legal_region__english_info__english_emd_name__icontains=english_query,
                )
                | Q(
                    jibuns__is_representative=True,
                    jibuns__legal_region__english_info__english_ri_name__icontains=english_query,
                )
            ).distinct()

        qs = qs.order_by('road_segment', 'management_no')

        paginator = Paginator(qs, RESULTS_PER_PAGE)
        page_obj = paginator.get_page(request.GET.get('page'))
        results = [
            (
                address, format_address_display(address),
                _matched_building_name(address), _matched_english_names(address),
            )
            for address in page_obj
        ]

        base_query = request.GET.copy()
        base_query.pop('page', None)
        querystring = base_query.urlencode()

    context = {
        'form': form,
        'roadname_exists': roadname_exists,
        'searched': searched,
        'page_obj': page_obj,
        'results': results,
        'is_paginated': page_obj.has_other_pages() if page_obj else False,
        'querystring': querystring,
        'building_name_searched': building_name_searched,
        'additional_info_missing': additional_info_missing,
        'english_searched': english_searched,
        'english_info_missing': english_info_missing,
    }
    return render(request, 'address/search.html', context)


def _matched_building_name(address):
    """§7.5 - 검색된 건물명 열에 보여줄 값. AddressAdditionalInfo의 두 이름 필드 중
    실제로 값이 있는 쪽을 우선순위 없이(그저 존재하는 쪽) 반환한다 - 어느 필드가
    검색어와 실제로 일치했는지까지는 구분하지 않는다(설계안 §7.5 범위 밖 명시)."""
    info = getattr(address, 'additional_info', None)
    if info is None:
        return ''
    return info.building_register_name or info.sigungu_building_name or ''


def _matched_english_names(address):
    """§9.3 - 검색된 매칭 영문명 열에 보여줄 값. 영문 도로명과(대표지번의) 영문
    지역명 중 실제로 값이 있는 것들을 콤마로 이어붙인다 - 어느 필드가 검색어와
    실제로 일치했는지까지는 구분하지 않는다(§9.3 범위 밖과 같은 논리)."""
    names = []
    road_english = getattr(address.road_segment.road_name, 'english_info', None)
    if road_english is not None and road_english.english_name:
        names.append(road_english.english_name)

    representative_jibun = address.jibuns.filter(is_representative=True).first()
    if representative_jibun is not None:
        region_english = getattr(representative_jibun.legal_region, 'english_info', None)
        if region_english is not None:
            names.extend(filter(None, [
                region_english.english_sido_name,
                region_english.english_sigungu_name,
                region_english.english_emd_name,
                region_english.english_ri_name,
            ]))
    return ', '.join(names)


@require_GET
def sigungu_options(request):
    """htmx 프래그먼트 - 시도 선택 시 시군구 <select>만 갱신한다(설계안 §1.1)."""
    sido = request.GET.get('sido', '')
    choices = (
        _distinct_choices('sigungu_name', sido_name=sido) if sido
        else _distinct_choices('sigungu_name')
    )
    return render(request, 'address/_sigungu_select.html', {'choices': choices})


@require_GET
def detail(request, pk):
    """설계안 §4/§8/§9/§10. 빈 상태 4가지(지번 적재 보류 / 건물 원천 미확보 vs
    매칭 없음 / 상세주소 원천 미확보 vs 매칭 건물에 상세주소 없음 / 행정동 매핑
    원천 미확보 vs 매핑 없음)를 여기서 구분한다."""
    address = get_object_or_404(
        Address.objects.select_related(
            'road_segment__road_name', 'road_segment__road_name__english_info', 'additional_info',
        ),
        pk=pk,
    )
    jibuns = list(address.jibuns.all().order_by('-is_representative', 'sequence_no'))
    matching_buildings = list(address.matching_buildings())
    matching_detail_addresses = list(address.matching_detail_addresses())
    matching_administrative_regions = list(address.matching_administrative_regions())

    representative_jibun = next((j for j in jibuns if j.is_representative), None)
    region_english_info = (
        getattr(representative_jibun.legal_region, 'english_info', None)
        if representative_jibun is not None else None
    )

    context = {
        'address': address,
        'display': format_address_display(address),
        'additional_info': getattr(address, 'additional_info', None),
        'jibuns': jibuns,
        'matching_buildings': matching_buildings,
        'building_source_exists': Building.objects.exists(),
        'matching_detail_addresses': matching_detail_addresses,
        'detail_address_source_exists': DetailAddress.objects.exists(),
        'road_english_info': getattr(address.road_segment.road_name, 'english_info', None),
        'region_english_info': region_english_info,
        'matching_administrative_regions': matching_administrative_regions,
        'region_mapping_source_exists': RegionMapping.objects.exists(),
        'has_representative_jibun': representative_jibun is not None,
    }
    return render(request, 'address/detail.html', context)
