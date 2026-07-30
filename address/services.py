"""Address 도메인을 가로지르는 조합 로직. 모델 하나로 감당 안 되는 비즈니스 로직의
표준 위치(services 모듈)로 둔다 - 범용 헬퍼(utils.py)와 구분.

설계 근거: doc/data-model/address-display-service-design-proposal.md.
"""

from dataclasses import dataclass

from .models import Address, RegionLevel


@dataclass(frozen=True)
class AddressDisplayResult:
    """`format_address_display()`의 결과. `reference`는 괄호를 포함하지 않는다 -
    호출부가 참고항목을 별도 UI 요소로 쓸 때 괄호를 다시 벗겨낼 필요가 없게 한다."""

    body: str
    reference: str

    @property
    def full(self) -> str:
        return f'{self.body} ({self.reference})' if self.reference else self.body


def format_address_display(address: Address) -> AddressDisplayResult:
    """행안부 "붙임1" 표기 규칙(source-schema-reference.md §13)을 정규화 모델
    기준으로 조합한다. 대표지번이 없으면(현재 이 프로젝트의 실제 DB 상태 -
    LegalRegion 미확보로 AddressJibun 적재가 보류 중) 법정동 관련 항목만 생략하고
    나머지를 조합한다(에러를 내지 않는다) - 상세 근거는 설계안 §5 참고.
    """
    road_name = address.road_segment.road_name

    representative_jibun = address.jibuns.filter(is_representative=True).first()
    body_emd_name = None
    reference_legal_name = None
    if representative_jibun is not None:
        legal_region = representative_jibun.legal_region
        reference_legal_name = legal_region.name
        if legal_region.level == RegionLevel.RI:
            body_emd_name = legal_region.parent.name

    building_main_no = int(address.building_main_no or '0')
    building_sub_no = int(address.building_sub_no or '0')
    building_no_str = str(building_main_no)
    if building_sub_no != 0:
        building_no_str += f'-{building_sub_no}'
    if address.is_underground == Address.UndergroundType.UNDERGROUND:
        building_no_str = f'지하 {building_no_str}'

    body_parts = [road_name.sido_name, road_name.sigungu_name]
    if body_emd_name:
        body_parts.append(body_emd_name)
    body_parts.append(road_name.name)
    body_parts.append(building_no_str)
    body = ' '.join(body_parts)

    reference_parts = []
    if reference_legal_name:
        reference_parts.append(reference_legal_name)
    additional_info = getattr(address, 'additional_info', None)
    if (
        additional_info is not None
        and additional_info.is_apartment_complex
        and additional_info.sigungu_building_name
    ):
        reference_parts.append(additional_info.sigungu_building_name)
    reference = ', '.join(reference_parts)

    return AddressDisplayResult(body=body, reference=reference)
