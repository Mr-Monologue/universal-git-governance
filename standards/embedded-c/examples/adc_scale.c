/**
 * @file adc_scale.c
 * @brief ADC 换算实现。
 * @note 模块不访问硬件寄存器，不分配动态内存。
 */

#include "adc_scale.h"

#include <stddef.h>
#include <stdint.h>

/**
 * @brief 将 ADC 原始码值换算为电压（mV）。
 *
 * 符号：r = raw_code（无量纲计数），F = full_scale_code（无量纲满量程码），
 * V = reference_mv（mV），y = result_mv（mV）；0 <= r <= F，F > 0，V > 0。
 * 关系：y = floor((r * V + floor(F / 2)) / F)，即最接近的整数毫伏，半值向上舍入。
 *
 * @param[in] raw_code ADC 原始码值，范围为 [0, full_scale_code]。
 * @param[in] full_scale_code ADC 满量程码值，例如 12 位无符号码值为 4095；必须 > 0。
 * @param[in] reference_mv 参考电压，单位 mV，必须 > 0。
 * @param[out] result_mv 输出电压，单位 mV；非 NULL，仅成功时写入。
 * @retval ADC_SCALE_OK 参数有效，换算成功。
 * @retval ADC_SCALE_INVALID_ARG 参数非法，输出保持不变。
 * @note 这是理想比例换算，不含 ADC 误差或参考电压校准。
 * @note 使用 64 位中间结果避免乘法溢出；适合宿主机单元测试。
 * @note 本函数无静态可变状态；多个调用者不得同时写同一输出地址。
 */
adc_scale_status adc_scale_convert_mv(uint16_t raw_code, uint16_t full_scale_code,
                                      uint32_t reference_mv, uint32_t *result_mv) {
    if ((result_mv == NULL) || (full_scale_code == 0U) || (reference_mv == 0U) ||
        (raw_code > full_scale_code)) {
        return ADC_SCALE_INVALID_ARG;
    }

    /* 乘法及舍入均使用 uint64_t，避免 32 位溢出。 */
    const uint64_t numerator = (uint64_t)raw_code * (uint64_t)reference_mv;
    const uint64_t rounded =
        (numerator + ((uint64_t)full_scale_code / 2U)) / (uint64_t)full_scale_code;

    /* raw_code <= full_scale_code，故 rounded <= reference_mv。 */
    *result_mv = (uint32_t)rounded;
    return ADC_SCALE_OK;
}
