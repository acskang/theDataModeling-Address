"""주소 검색 화면의 폼. 설계 근거: doc/design/address-search-design-proposal.md §1.1.

시도/시군구 선택지는 하드코딩하지 않고 RoadName의 실제 데이터에서 distinct 값으로
만든다(설계안 §1.1 - road-design-proposal.md가 이미 이 두 필드를 시군구 단위로
비정규화 저장하기로 확정해 둔 것을 그대로 재사용).
"""

from django import forms
from django.urls import reverse

from .models import RoadName


def _distinct_choices(field_name, **filters):
    """RoadName에서 field_name의 distinct 값을 (value, value) 쌍으로 만든다.
    맨 앞의 빈 값('', '선택')은 ChoiceField의 required=True 검증(Field.empty_values에
    빈 문자열이 포함되어 있어 choices 소속 여부보다 먼저 걸러진다)과 자연스럽게
    맞물려, 플레이스홀더를 보여주면서도 "필수 선택"을 그대로 강제한다.

    빈 문자열 값 자체는 실제 선택지에서 제외한다(2026-07-29 수정) - 세종특별자치시처럼
    RoadName.sigungu_name이 전부 빈 문자열인 시도가 실제로 있다(세종은 시군구 하위
    구분 자체가 없는 행정구역이라 원본 데이터에도 없음). 이걸 걸러내지 않으면
    "('', '선택')"과 "('', '')"이 나란히 생겨 사실상 고를 게 없는 빈 항목이 하나 더
    보였다. filters가 있는데(특정 시도로 좁혔는데) 실제 값이 하나도 안 남으면 그
    시도는 하위 구분이 없다는 뜻이므로 플레이스홀더 문구도 그 사실을 알려준다."""
    qs = RoadName.objects.filter(**filters) if filters else RoadName.objects.all()
    values = qs.order_by(field_name).values_list(field_name, flat=True).distinct()
    real_values = [value for value in values if value]
    if filters and not real_values:
        return [('', '해당 시도는 시군구 구분이 없음')]
    return [('', '선택')] + [(value, value) for value in real_values]


class AddressSearchForm(forms.Form):
    sido = forms.ChoiceField(label='시도', choices=())
    sigungu = forms.ChoiceField(label='시군구', choices=())
    road_name = forms.CharField(label='도로명', required=False)
    building_no = forms.CharField(
        label='건물번호', required=False, help_text='예: 12 또는 12-3(본번-부번)',
    )
    building_name = forms.CharField(
        label='건물명(아파트명 등)', required=False,
        help_text='건축물대장건물명 또는 시군구용건물명에 포함된 문자열로 검색합니다',
    )
    english_query = forms.CharField(
        label='영문 검색(도로명/지역명)', required=False,
        help_text='영문 도로명 또는 영문 시도/시군구/읍면동/리명에 포함된 문자열로 검색합니다',
    )
    include_abolished = forms.BooleanField(label='폐지된 주소 포함', required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        selected_sido = self.data.get('sido') if self.is_bound else None
        self.fields['sido'].choices = _distinct_choices('sido_name')
        sigungu_choices = (
            _distinct_choices('sigungu_name', sido_name=selected_sido) if selected_sido
            else _distinct_choices('sigungu_name')
        )
        self.fields['sigungu'].choices = sigungu_choices
        # 세종특별자치시처럼 시군구 하위 구분이 아예 없는 시도는 선택지가 빈 값
        # 하나뿐이다(위 _distinct_choices 설명 참고) - 이 경우까지 "필수 선택"을
        # 강제하면 그 시도는 영원히 검색할 수 없게 된다(2026-07-29 발견 - 세종 주소
        # 업로드 후 실제로 검색이 막혔었다). 시군구가 실제로 있는 시도는 여전히
        # 필수로 남는다.
        if len(sigungu_choices) == 1:
            self.fields['sigungu'].required = False

        text_input_class = 'border border-border rounded-lg px-3 py-2 w-full'
        self.fields['sido'].widget.attrs.update({
            'class': text_input_class,
            # 시도 선택 시 시군구 <select>만 htmx로 다시 받아온다(설계안 §1.1 cascading select).
            'hx-get': reverse('address:sigungu_options'),
            'hx-target': '#id_sigungu',
            'hx-swap': 'outerHTML',
            'hx-trigger': 'change',
        })
        self.fields['sigungu'].widget.attrs.update({'class': text_input_class})
        self.fields['road_name'].widget.attrs.update({'class': text_input_class})
        self.fields['building_no'].widget.attrs.update({'class': text_input_class})
        self.fields['building_name'].widget.attrs.update({'class': text_input_class})
        self.fields['english_query'].widget.attrs.update({'class': text_input_class})

    def parse_building_no(self):
        """건물번호 입력("12" 또는 "12-3")을 (건물본번, 건물부번) 문자열 쌍으로 분리한다.
        format_address_display()가 반대 방향(두 필드 -> "12-3" 문자열)으로 하는 조합을
        역으로 파싱하는 것 - 부번을 안 적으면 부번 조건 없이 본번만으로 찾는다(부번이
        있는 세부 주소까지 폭넓게 포함해서 보여주는 쪽이 검색 화면에서 더 안전한
        기본값이라고 판단 - 실데이터로 이 가정이 깨지면 재검토)."""
        raw = self.cleaned_data.get('building_no', '').strip()
        if not raw:
            return None, None
        main_no, _, sub_no = raw.partition('-')
        main_no = main_no.strip()
        sub_no = sub_no.strip()
        return (main_no or None), (sub_no or None)
